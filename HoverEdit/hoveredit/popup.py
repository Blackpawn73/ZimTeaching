# Copyright 2026 HoverEdit contributors
# License: GPL-2.0-or-later (same as Zim)

'''Window management: the floating container.

A non-modal C{Gtk.Popover} attached to the host editor is used instead
of a separate top-level window because:

  - GTK positions popovers itself, inside the host window, on every
    backend (Win32, X11, Wayland, macOS). Wayland does not let clients
    position top-level windows, so a "floating window next to the link"
    cannot be implemented portably with C{Gtk.Window.move()}.
  - A non-modal popover does not take keyboard focus when shown
    (C{gtk_popover_show} only grabs focus when modal) and never needs
    window-manager cooperation for focus on Windows.
  - It always uses the current GTK theme (light/dark) and HiDPI scale,
    and it can never end up off-screen or on another monitor.
  - Zim itself already uses C{Gtk.Popover} in the editor (anchor popover).

Trade-off: the popover cannot extend beyond the Zim window, so its size
is limited by the window size (see L{prefs.fit_size}).
'''

import logging

from gi.repository import GLib
from gi.repository import Gdk
from gi.repository import Gtk

from .prefs import fit_size, choose_vertical_side

import builtins
_ = getattr(builtins, '_', None) or (lambda text: text) # Zim installs gettext '_'


logger = logging.getLogger('zim.plugins.hoveredit')


MARGIN = 12        # keep this far from the window edge (logical px)
ARROW_SPACE = 16   # popover arrow + border
GRIP_SIZE = 14


class ResizeGrip(Gtk.EventBox):
	'''Small corner handle to resize the popup content by dragging'''

	def __init__(self, on_resize):
		Gtk.EventBox.__init__(self)
		self._on_resize = on_resize
		self._start = None
		self.set_tooltip_text(_('Drag to resize')) # T: tooltip for resize grip
		self.add_events(
			Gdk.EventMask.BUTTON_PRESS_MASK
			| Gdk.EventMask.BUTTON_RELEASE_MASK
			| Gdk.EventMask.POINTER_MOTION_MASK
		)
		try:
			import gi
			gi.require_foreign('cairo')
		except (ImportError, AttributeError):
			# Some GTK installations have no Python Cairo bridge.
			area = Gtk.Label()
			area.set_text('◢')
		else:
			area = Gtk.DrawingArea()
			area.connect('draw', self._on_draw)
		area.set_size_request(GRIP_SIZE, GRIP_SIZE)
		self.add(area)
		self.connect('realize', self._on_realize)
		self.connect('button-press-event', self._on_press)
		self.connect('button-release-event', self._on_release)
		self.connect('motion-notify-event', self._on_motion)

	def _on_realize(self, *a):
		try:
			cursor = Gdk.Cursor.new_from_name(self.get_display(), 'se-resize')
			if cursor is not None:
				self.get_window().set_cursor(cursor)
		except Exception:
			pass

	def _on_draw(self, widget, cr):
		ctx = widget.get_style_context()
		color = ctx.get_color(ctx.get_state())
		cr.set_source_rgba(color.red, color.green, color.blue, 0.45)
		cr.set_line_width(1.0)
		w = widget.get_allocated_width()
		h = widget.get_allocated_height()
		for i in (4, 8, 12):
			cr.move_to(w - i, h - 1)
			cr.line_to(w - 1, h - i)
		cr.stroke()
		return False

	def _on_press(self, widget, event):
		if event.button == 1:
			self._start = (event.x_root, event.y_root)
			self._on_resize('begin', 0, 0)
			return True
		return False

	def _on_motion(self, widget, event):
		if self._start is not None:
			dx = event.x_root - self._start[0]
			dy = event.y_root - self._start[1]
			self._on_resize('drag', dx, dy)
			return True
		return False

	def _on_release(self, widget, event):
		if self._start is not None and event.button == 1:
			self._start = None
			self._on_resize('end', 0, 0)
			return True
		return False


class PreviewPopup(object):
	'''The floating container: header (title, badge, buttons), body
	(editor or placeholder) and footer (status, resize grip).

	@param host: the host widget the popover is attached to (the host
	PageView; not its TextView, because a popover relative to a widget
	inside a scrolled window is hidden when the anchor scrolls away)
	@param handler: object with callbacks: C{popup_enter()},
	C{popup_leave()}, C{popup_button_press()}, C{close_clicked()},
	C{open_clicked()}, C{popup_closed()}
	'''

	def __init__(self, host, handler):
		self.host = host
		self.handler = handler
		self._drag_base = None
		self._last_rect = None
		self._side = Gtk.PositionType.BOTTOM
		self._placeholder_cb = None

		p = Gtk.Popover()
		p.set_relative_to(host)
		p.set_modal(False)
		p.set_position(Gtk.PositionType.BOTTOM)
		if hasattr(p, 'set_constrain_to'): # GTK >= 3.20
			try:
				p.set_constrain_to(Gtk.PopoverConstraint.WINDOW)
			except Exception:
				pass
		p.add_events(
			Gdk.EventMask.ENTER_NOTIFY_MASK
			| Gdk.EventMask.LEAVE_NOTIFY_MASK
			| Gdk.EventMask.BUTTON_PRESS_MASK
		)
		p.get_style_context().add_class('zim-hoveredit')
		self.popover = p

		vbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
		self.vbox = vbox

		# Header
		header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
		header.set_border_width(2)
		self.level = Gtk.Label()
		self.level.set_markup('<b>%d</b>' % handler.depth)
		self.level.set_tooltip_text(_('Preview level'))
		self.level.get_style_context().add_class('dim-label')
		self.insert_button = Gtk.Button()
		self.insert_button.set_label(_('Insert ▾'))
		self.insert_button.set_relief(Gtk.ReliefStyle.NONE)
		self.insert_button.set_focus_on_click(False)
		self.insert_button.set_tooltip_text(_('Insert or format content in this page'))
		self.insert_button.set_no_show_all(True)
		self.insert_button.connect('clicked', lambda *args: self.handler.insert_clicked())
		self.pin_button = Gtk.Button()
		self.pin_button.set_relief(Gtk.ReliefStyle.NONE)
		self.pin_button.set_focus_on_click(False)
		self.pin_button.connect('clicked', lambda *args: self.handler.pin_clicked())
		self.set_pin(False)
		self.title = Gtk.Label()
		self.title.set_xalign(0.0)
		self.title.set_hexpand(True)
		try:
			from gi.repository import Pango
			self.title.set_ellipsize(Pango.EllipsizeMode.MIDDLE)
		except Exception:
			pass
		self.badge = Gtk.Label()
		self.badge.get_style_context().add_class('dim-label')
		self.badge.set_no_show_all(True)

		self.detach_button = self._icon_button(
			'window-new-symbolic', _('Detach into a separate window'),
			lambda *a: self.handler.detach_clicked())
		self.detach_button.set_no_show_all(True)
		self.open_button = self._icon_button(
			'go-jump-symbolic', _('Open page in editor'), # T: tooltip HoverEdit
			lambda *a: self.handler.open_clicked())
		self.close_button = self._icon_button(
			'window-close-symbolic', _('Close (Esc)'), # T: tooltip HoverEdit
			lambda *a: self.handler.close_clicked())

		header.pack_start(self.level, False, False, 6)
		header.pack_start(self.title, True, True, 4)
		header.pack_start(self.badge, False, False, 4)
		header.pack_end(self.close_button, False, False, 0)
		header.pack_end(self.open_button, False, False, 0)
		header.pack_end(self.detach_button, False, False, 0)
		header.pack_end(self.pin_button, False, False, 0)
		header.pack_end(self.insert_button, False, False, 0)
		vbox.pack_start(header, False, False, 0)
		vbox.pack_start(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL), False, False, 0)

		# Body: editor container + placeholder
		self.body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
		self.body.set_vexpand(True)
		vbox.pack_start(self.body, True, True, 0)

		self.placeholder = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
		self.placeholder.set_valign(Gtk.Align.CENTER)
		self.placeholder.set_border_width(18)
		self.placeholder_label = Gtk.Label()
		self.placeholder_label.set_line_wrap(True)
		self.placeholder_label.set_justify(Gtk.Justification.CENTER)
		self.placeholder_button = Gtk.Button()
		self.placeholder_button.set_halign(Gtk.Align.CENTER)
		self.placeholder_button.connect('clicked', self._on_placeholder_clicked)
		self.placeholder.pack_start(self.placeholder_label, False, False, 0)
		self.placeholder.pack_start(self.placeholder_button, False, False, 0)
		self.placeholder.set_no_show_all(True)
		vbox.pack_start(self.placeholder, True, True, 0)

		# Footer: status + grip
		footer = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
		self.back_button = self._icon_button('go-previous-symbolic', _('Back in this preview'),
			lambda *a: self.handler.travel(-1))
		self.forward_button = self._icon_button('go-next-symbolic', _('Forward in this preview'),
			lambda *a: self.handler.travel(1))
		self.position = Gtk.Label()
		for widget in (self.back_button, self.position, self.forward_button):
			widget.set_no_show_all(True)
			footer.pack_start(widget, False, False, 0)
		self.status = Gtk.Label()
		self.status.set_xalign(0.0)
		self.status.get_style_context().add_class('dim-label')
		try:
			from gi.repository import Pango
			self.status.set_ellipsize(Pango.EllipsizeMode.END)
		except Exception:
			pass
		footer.pack_start(self.status, True, True, 6)
		self.grip = ResizeGrip(self._on_grip)
		footer.pack_end(self.grip, False, False, 0)
		vbox.pack_end(footer, False, False, 0)

		p.add(vbox)
		vbox.show_all()

		p.connect('enter-notify-event', self._on_enter)
		p.connect('leave-notify-event', self._on_leave)
		p.connect('button-press-event', self._on_button_press)
		p.connect('closed', self._on_closed)

	@staticmethod
	def _icon_button(icon, tooltip, callback):
		button = Gtk.Button.new_from_icon_name(icon, Gtk.IconSize.MENU)
		button.set_relief(Gtk.ReliefStyle.NONE)
		button.set_tooltip_text(tooltip)
		button.set_focus_on_click(False)
		button.connect('clicked', callback)
		return button

	# -- content

	def set_pin(self, pinned):
		self.pin_button.set_label(_('Unpin') if pinned else _('Pin'))
		self.pin_button.set_tooltip_text(_('Keep this preview open when focus changes'))

	def set_title(self, title, badge=None):
		self.title.set_markup('<b>%s</b>' % GLib.markup_escape_text(title or ''))
		self.title.set_tooltip_text(title or '')
		if badge:
			self.badge.set_text(badge)
			self.badge.show()
		else:
			self.badge.hide()

	def set_history(self, history, wrap):
		for widget in (self.back_button, self.position, self.forward_button):
			if len(history) > 1:
				widget.show()
			else:
				widget.hide()
		if len(history) > 1:
			self.position.set_text('%d / %d' % (history.index + 1, len(history)))
			for button, direction in ((self.back_button, -1), (self.forward_button, 1)):
				dest = history.destination(direction, wrap)
				button.set_sensitive(dest is not None)
				if dest is not None:
					button.set_tooltip_text(history.visits[dest].name)

	def set_status(self, text):
		self.status.set_text(text or '')

	def show_editor(self):
		self.detach_button.hide()
		self.insert_button.hide()
		self.placeholder.hide()
		self.body.show()

	def show_placeholder(self, text, button_label=None, callback=None):
		self.detach_button.hide()
		self.insert_button.hide()
		self.body.hide()
		self.placeholder_label.set_text(text)
		self._placeholder_cb = callback
		if button_label and callback:
			self.placeholder_button.set_label(button_label)
			self.placeholder_button.show()
		else:
			self.placeholder_button.hide()
		self.placeholder_label.show()
		self.placeholder.show()

	def _on_placeholder_clicked(self, *a):
		cb = self._placeholder_cb
		if cb is not None:
			cb()

	# -- geometry

	def present(self, rect, want_w, want_h):
		'''Show the popup next to C{rect} (host coordinates).
		Size is fitted into the host window; the side (below/above) is
		chosen by available space.
		'''
		self._last_rect = rect
		toplevel = self.host.get_toplevel()
		win_w = toplevel.get_allocated_width()
		win_h = toplevel.get_allocated_height()
		top = self.host.translate_coordinates(toplevel, rect.x, rect.y)
		top_y = top[1] if top else rect.y
		side, avail_h = choose_vertical_side(
			top_y, top_y + rect.height, win_h, want_h + ARROW_SPACE, MARGIN)
		w, h = fit_size(want_w, want_h, win_w - 2 * MARGIN, avail_h - ARROW_SPACE)
		self._side = Gtk.PositionType.BOTTOM if side == 'below' else Gtk.PositionType.TOP
		if self.handler.parent and top:
			# Prefer a side-by-side layout. If both sides are crowded,
			# overlap the preceding preview but keep the link exposed.
			parent = self.handler.parent.popup.popover
			origin = parent.translate_coordinates(toplevel, 0, 0)
			x = top[0]
			left, right = x - MARGIN, win_w - x - MARGIN
			if origin:
				lgap = origin[0] - MARGIN
				rgap = win_w - origin[0] - parent.get_allocated_width() - MARGIN
			else:
				lgap = rgap = 0
			adjacent = max(lgap, rgap) >= 380
			if adjacent or max(left, right) >= 380:
				use_right = rgap >= lgap if adjacent else right >= left
				self._side = Gtk.PositionType.RIGHT if use_right else Gtk.PositionType.LEFT
				space = max(lgap, rgap) if adjacent else max(left, right)
				offset = 0 if adjacent else min(140, max(10, space - want_w - 48))
				w, h = fit_size(want_w, want_h, space - offset - 54, win_h - 2*MARGIN - 36)
				point = Gdk.Rectangle()
				point.y, point.height = rect.y, rect.height
				point.width = 2
				if adjacent:
					edge = origin[0] + parent.get_allocated_width() if use_right else origin[0]
					point.x = rect.x + edge - x
				else:
					point.x = rect.x + (offset if use_right else -offset)
				rect = point
		self.popover.set_position(self._side)
		self.popover.set_pointing_to(rect)
		self.vbox.set_size_request(w, h)
		if not self.popover.get_visible():
			# Match instant hide(). Closing a still-animating popup can
			# leave GTK's frame clock in an inconsistent state.
			self.popover.show()

	def re_present(self):
		if self._last_rect is not None:
			w, h = self.vbox.get_size_request()
			self.present(self._last_rect, w, h)

	def _on_grip(self, phase, dx, dy):
		if phase == 'begin':
			# resizing counts as using the popup: it must not be dismissed
			# when the pointer leaves it while dragging
			self.handler.popup_button_press()
			self._drag_base = (self.vbox.get_allocated_width(), self.vbox.get_allocated_height())
		elif phase == 'drag' and self._drag_base:
			w0, h0 = self._drag_base
			if self._side == Gtk.PositionType.LEFT:
				dx = -dx
			if self._side == Gtk.PositionType.TOP:
				dy = -dy # grip sits next to the link: drag away from it to grow
			toplevel = self.host.get_toplevel()
			w, h = fit_size(
				w0 + dx, h0 + dy,
				toplevel.get_allocated_width() - 2 * MARGIN,
				toplevel.get_allocated_height() - 2 * MARGIN,
			)
			self.vbox.set_size_request(w, h)
		elif phase == 'end':
			self._drag_base = None
			self.handler.remember_size(self.vbox.get_allocated_width(), self.vbox.get_allocated_height())

	def hide(self):
		# Hide immediately before releasing the text buffer.
		self.popover.hide()

	def is_visible(self):
		return self.popover.get_visible()

	def contains(self, widget):
		return widget is not None and (
			widget is self.popover or widget.is_ancestor(self.popover))

	def pointer_inside(self):
		'''Geometry check of the pointer against the popover window.
		Used when the dismiss timer fires (no polling).'''
		if not self.popover.get_visible():
			return False
		window = self.popover.get_window()
		if window is None:
			return False
		try:
			seat = window.get_display().get_default_seat()
			device = seat.get_pointer()
			_win, x, y, _mask = window.get_device_position(device)
		except Exception:
			try:
				x, y = self.popover.get_pointer()
			except Exception:
				return False
		return 0 <= x < window.get_width() and 0 <= y < window.get_height()

	# -- events

	def _on_enter(self, widget, event):
		self.handler.popup_enter()
		return False

	def _on_leave(self, widget, event):
		if event.detail != Gdk.NotifyType.INFERIOR:
			self.handler.popup_leave()
		return False

	def _on_button_press(self, widget, event):
		self.handler.popup_button_press()
		return False

	def _on_closed(self, *a):
		self.handler.popup_closed()

	def destroy(self):
		try:
			self.popover.hide()
			self.popover.destroy()
		except Exception:
			logger.debug('Error destroying popover', exc_info=True)
