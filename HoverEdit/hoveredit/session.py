# Copyright 2026 HoverEdit contributors
# License: GPL-2.0-or-later (same as Zim)

'''Glue between one host editor (a Zim PageView in the main window or
in a secondary page window), the interaction state machine, the popup
container and the embedded editor.

HoverSession implements the "view" interface used by
L{controller.HoverController} and translates GTK / Zim signals into
controller events.
'''

import logging

from gi.repository import GLib
from gi.repository import Gdk
from gi.repository import Gtk

from zim.signals import ConnectorMixin
from zim.gui.widgets import strip_boolean_result

from .controller import HoverController, EDITING, PREVIEW, CLOSING, HOVER_PENDING
from .prefs import read_settings
from .resolver import (
	href_from_link, is_page_link, resolve_target, attachment_link, web_link, source_size, has_loaded_buffer,
	KIND_PAGE, KIND_MISSING,
)
from .popup import PreviewPopup
from .history import History
from .shortcuts import Bindings, show_labels
from .editor import PageEditor, MODE_EDIT, MODE_READONLY, MODE_SHARED

import builtins
_ = getattr(builtins, '_', None) or (lambda text: text) # Zim installs gettext '_'


logger = logging.getLogger('zim.plugins.hoveredit')


#: Pages bigger than this (bytes on disk) are not loaded on hover; the
#: popup offers a button instead, so a hover can never freeze the UI on
#: a huge page. Pages already loaded elsewhere are shown immediately.
LARGE_PAGE_BYTES = 256 * 1024

_MODIFIER_KEYS = set()
for _name in ('Shift_L', 'Shift_R', 'Control_L', 'Control_R', 'Alt_L', 'Alt_R',
		'Meta_L', 'Meta_R', 'Super_L', 'Super_R', 'Hyper_L', 'Hyper_R',
		'Caps_Lock', 'ISO_Level3_Shift', 'Num_Lock'):
	_kv = Gdk.keyval_from_name(_name)
	if _kv:
		_MODIFIER_KEYS.add(_kv)
_CTRL_KEYS = {Gdk.keyval_from_name('Control_L'), Gdk.keyval_from_name('Control_R')}
_KEY_ESCAPE = Gdk.keyval_from_name('Escape')
_KEY_F1 = Gdk.keyval_from_name('F1')
_KEY_F35 = Gdk.keyval_from_name('F35')

_BUTTON_MASK = int(
	Gdk.ModifierType.BUTTON1_MASK | Gdk.ModifierType.BUTTON2_MASK | Gdk.ModifierType.BUTTON3_MASK)
_BLOCKING_MODS = int(
	Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.MOD1_MASK
	| Gdk.ModifierType.SUPER_MASK | Gdk.ModifierType.META_MASK)


def _event_state(event):
	if event is None:
		return None
	try:
		res = event.get_state()
	except Exception:
		return getattr(event, 'state', None)
	if isinstance(res, tuple):
		return res[1] if res[0] else None
	return res


class GLibScheduler(object):
	'''Scheduler interface for the controller, backed by GLib timers'''

	def timeout_add(self, ms, callback):
		return GLib.timeout_add(int(ms), callback)

	def source_remove(self, source_id):
		try:
			GLib.source_remove(source_id)
		except Exception:
			pass # already fired / removed


class HoverSession(ConnectorMixin):
	'''One per host PageView.'''

	def __init__(self, plugin, host, navigation, parent=None):
		self.parent = parent
		self.root = parent.root if parent else self
		self.depth = parent.depth + 1 if parent else 1
		self.child = None
		self.pinned = False
		self._cycle = None
		self._draft = False
		self._insert_menu = None
		self._inserting = False
		self._bindings = None
		self.history = History()
		self._switching = False
		self._follow_id = None
		self._changing_focus = False
		self.plugin = plugin
		self.host = host
		self.notebook = host.notebook
		self.navigation = navigation
		self.window = host.get_toplevel()
		self.attachment = None
		self.popup = None
		self.editor = PageEditor(self.notebook, navigation)
		self.target = None
		self._buttons_down = False
		self._recheck_href = None
		self._shutdown = False
		self.controller = HoverController(self, parent.controller.scheduler if parent else GLibScheduler(), self.settings)

		tv = host.textview
		self.inline = None
		if hasattr(tv, 'add_child_in_window'):
			from .inline import InlineView
			self.inline = InlineView(self)
		tv.add_events(Gdk.EventMask.LEAVE_NOTIFY_MASK | Gdk.EventMask.SCROLL_MASK)
		self.connectto(tv, 'motion-notify-event', self.on_host_motion)
		self.connectto(tv, 'link-enter', self.on_link_enter)
		self.connectto(tv, 'link-leave', self.on_link_leave)
		self.connectto(tv, 'enter-notify-event', self.on_host_enter_notify)
		self.connectto(tv, 'leave-notify-event', self.on_host_leave_notify)
		self.connectto(tv, 'button-press-event', self.on_host_button_press)
		self.connectto(tv, 'button-release-event', self.on_host_button_release)
		self.connectto(tv, 'key-press-event', self.on_host_key_press)
		self.connectto(tv, 'scroll-event', self.on_host_scroll)
		self.connectto(tv, 'drag-begin', self.on_host_drag_begin)

		# The root owns all global events. Descendants only monitor
		# the links and input inside their own immediate parent.
		if parent is not None:
			return

		if hasattr(Gtk.AccelMap, 'get'):
			self._accel_map = Gtk.AccelMap.get()
			self.connectto(self._accel_map, 'changed', self._invalidate_bindings)

		self.connectto(host, 'page-changed', self.on_host_page_changed)
		self.connectto(host, 'readonly-changed', self.on_host_readonly_changed)
		self.connectto(host, 'destroy', self.on_host_destroy)

		self.connectto(self.notebook, 'stored-page', self.on_stored_page)
		for signal in ('move-page', 'delete-page'):
			self.connectto(self.notebook, signal, self.on_notebook_before_change)
		for signal in ('moved-page', 'deleted-page'):
			self.connectto(self.notebook, signal, self.on_notebook_after_change)

		self.connectto(plugin.preferences, 'changed', self.on_preferences_changed)
		try:
			from zim.plugins import PluginManager
			self.connectto(PluginManager.insertedobjects, 'changed', self.on_objecttypes_changed)
			self.connectto(PluginManager, 'extensions-changed', self._extensions_changed)
		except Exception:
			logger.debug('Could not connect to insertedobjects', exc_info=True)

		if isinstance(self.window, Gtk.Window):
			self.connectto(self.window, 'set-focus', self.on_window_set_focus)
			self.connectto(self.window, 'key-press-event', self.on_window_key_press)
			try:
				self.connectto(self.window, 'key-release-event', self.on_window_key_release)
			except TypeError:
				pass
			self.connectto(self.window, 'delete-event', self.on_window_delete_event)
			try:
				# MainWindow emits "close" before it hides/destroys itself;
				# PageWindow has no such signal (TypeError)
				self.connectto(self.window, 'close', self.on_window_close)
			except TypeError:
				pass

	# ------------------------------------------------------------------
	# helpers

	def visible_levels(self):
		node = self
		while node is not None and node.is_visible():
			yield node
			node = node.child

	def deepest(self):
		node = self
		while node.child and node.child.is_visible():
			node = node.child
		return node

	def ancestors(self):
		node = self.parent
		while node:
			yield node
			node = node.parent

	def branch_pinned(self):
		return any(node.pinned for node in self.visible_levels())

	def _protected(self):
		return any(n.pinned or n.controller.state in (EDITING, CLOSING)
			for n in self.visible_levels())

	def _allowed(self):
		if self._shutdown or self.depth > self.settings().max_depth:
			return False
		if self.parent is None:
			return True
		return (self.parent.is_visible() and self.parent.editor.page is not None
			and self.parent.editor.page is self.host.page
			and all(n.controller.state in (PREVIEW, EDITING) for n in self.ancestors()))

	def _ensure_child(self):
		if self.child is None and self.editor.page is not None and self.depth <= self.settings().max_depth:
			self.child = HoverSession(self.plugin, self.editor.pageview, self.navigation, parent=self)

	def _close_children(self):
		if self.child is None:
			return True
		self.child._cancel_follow()
		self.child.controller.candidate = None
		self.child._buttons_down = False
		self.child._recheck_href = None
		return self.child.controller.request_close()

	def _arm_parent(self):
		parent = self.parent
		if parent and parent.controller.state == PREVIEW and not parent.pointer_in_popup():
			parent.controller.popup_leave()

	def pin_clicked(self):
		self.pinned = not self.pinned
		self.popup.set_pin(self.pinned)
		if self.pinned:
			self.controller.popup_enter()
			for parent in self.ancestors():
				parent.controller.popup_enter()
		elif not self.pointer_in_popup():
			self.controller.popup_leave()

	def remember_size(self, width, height):
		from .prefs import RANGES
		for key, value in (('window_width', width), ('window_height', height)):
			low, high = RANGES[key]
			self.plugin.preferences[key] = max(low, min(high, int(value)))

	def _find_cycle(self, target):
		if self.parent is None or target.kind not in (KIND_PAGE, KIND_MISSING):
			return None
		for parent in self.ancestors():
			if parent.editor.page is not None and target.page.isequal(parent.editor.page):
				return parent
		if self.root.host.page and target.page.isequal(self.root.host.page):
			return self.root.host
		return None

	def return_to_source(self):
		match = self._cycle
		if match is self.root.host:
			if self.root.controller.request_close():
				match.grab_focus()
		elif match is not None and match._close_children():
			match.editor.pageview.grab_focus()

	def settings(self):
		return read_settings(self.plugin.preferences)

	def _ensure_popup(self):
		if self.popup is None:
			self.popup = PreviewPopup(self.root.host, self)
		return self.popup

	def _host_readonly(self):
		# PageView._readonly_set is the window level "editable" toggle.
		# Using it (rather than host.readonly) means a read-only *source*
		# page does not make the preview read-only.
		value = getattr(self.root.host, '_readonly_set', None)
		if value is None:
			value = getattr(self.root.host, 'readonly', False)
		return bool(value)

	def _mode_for(self, page):
		if self.plugin.is_page_displayed(page, self.notebook):
			# Protect shared cursor marks even with editing switched off.
			return MODE_SHARED
		if not self.settings().enable_editing or self._host_readonly():
			return MODE_READONLY
		return MODE_EDIT

	def _pointer_rect(self):
		'''Rectangle (host coordinates) under the pointer, one text line
		high, for the popover to point at.'''
		tv = self.host.textview
		rect = Gdk.Rectangle()
		try:
			x, y = tv.get_pointer()
		except Exception:
			x, y = 0, 0
		line_y, line_h = y - 8, 16
		try:
			bx, by = tv.window_to_buffer_coords(Gtk.TextWindowType.TEXT, x, y)
			it = strip_boolean_result(tv.get_iter_at_location(bx, by))
			if it is not None:
				ly, lh = tv.get_line_yrange(it)
				_wx, wy = tv.buffer_to_window_coords(Gtk.TextWindowType.TEXT, 0, ly)
				line_y, line_h = wy, max(lh, 8)
		except Exception:
			logger.debug('pointer rect fallback', exc_info=True)
		pos = tv.translate_coordinates(self.root.host, x, line_y)
		if pos is None:
			pos = (x, line_y)
		rect.x, rect.y = int(pos[0]) - 1, int(pos[1])
		rect.width, rect.height = 2, int(line_h)
		return rect

	def _modifier_state(self):
		state = _event_state(Gtk.get_current_event())
		if state is None:
			try:
				keymap = Gdk.Keymap.get_for_display(self.host.get_display())
				state = keymap.get_modifier_state()
			except Exception:
				state = 0
		state = int(state)
		ctrl = bool(state & int(Gdk.ModifierType.CONTROL_MASK))
		buttons = bool(state & _BUTTON_MASK)
		return ctrl, buttons

	# ------------------------------------------------------------------
	# view interface for HoverController

	def show(self, href):
		if not self._allowed() or self._protected():
			return False
		source = getattr(self.host, 'page', None)
		if source is None:
			return False
		if not self.plugin.claim(self.root):
			return False # another popup could not be closed

		if not self._close_children():
			return False
		url = web_link(href)
		file_link = attachment_link(href)
		if ((file_link and not self.settings().attachment_previews)
				or (url and not self.settings().web_cards)):
			return False
		target = None if (file_link or url) else resolve_target(self.notebook, source, href)
		popup = self._ensure_popup()
		for parent in self.ancestors():
			parent.controller.popup_enter()

		# Replacing an unedited preview by another page: save just in case
		# (e.g. text dropped onto it) and detach the old buffer first
		if self.editor.page is not None:
			if not self.editor.save():
				return False
			self.editor.detach()

		self.history.clear()
		self._clear_attachment()
		if url:
			from .webview import WebCard
			self.target = self._cycle = None
			self._draft = False
			self.attachment = WebCard(popup, url)
			popup.set_history(self.history, False)
		elif file_link:
			self.target = self._cycle = None
			self._draft = False
			try:
				from .fileview import AttachmentView
				folder = self.notebook.get_attachments_dir(source)
				self.attachment = AttachmentView(popup, self.notebook.folder.path,
					folder.path if folder else None, file_link)
			except Exception as exc:
				logger.exception('HoverEdit could not start a file preview')
				popup.set_title(_('Attachment preview'), file_link[1].upper())
				detail = getattr(exc,'name',None) or type(exc).__name__
				popup.show_placeholder(_('Could not start the file preview (%s). Check Tools → Prepare presentation.') % detail)
			popup.set_history(self.history, False)
		else:
			if target.path is not None:
				self.history.visit(target.path.name, target.anchor)
			self._display(target)
		settings = self.settings()
		popup.present(self._pointer_rect(), settings.window_width, settings.window_height)
		return True

	def _clear_attachment(self):
		if self.attachment:
			preview, self.attachment = self.attachment, None
			preview.close()

	def _display(self, target):
		popup = self.popup
		title = target.path.name if target.path is not None else target.href
		if target.anchor:
			title += '#' + target.anchor
		self.target = target
		self._draft = False

		self._cycle = self._find_cycle(target)
		if self._cycle is not None:
			where = _('the main page') if self._cycle is self.root.host else _('level %d') % self._cycle.depth
			popup.show_placeholder(_('Already open in %s.') % where,
				_('Return to page'), self.return_to_source)
			popup.set_title(title, _('already open'))
		elif target.kind == KIND_PAGE:
			page = target.page
			if source_size(page) > LARGE_PAGE_BYTES and not has_loaded_buffer(page):
				size_kb = source_size(page) // 1024
				popup.show_placeholder(
					_('Large page (%i kB). Loading it may take a moment.') % size_kb,
					_('Load preview'), # T: button in HoverEdit popup
					lambda: self._load_into_editor(target),
				)
				popup.set_title(title)
			else:
				if not self._load_into_editor(target, present=False):
					pass # placeholder already shown
				popup.set_title(title, self._badge())
		elif target.kind == KIND_MISSING:
			page = target.page
			mode = self._mode_for(page)
			if mode == MODE_SHARED or page.source_file.exists():
				# This can also be an existing page with an unsaved empty buffer.
				self._load_into_editor(target, present=False)
				popup.set_title(title, self._badge())
			elif mode == MODE_EDIT and not self.notebook.readonly and not page.readonly:
				# PageView creates a template buffer and marks it as showing_template.
				# Do not force a write here or when dismissing an untouched preview.
				self._draft = True
				if not self._load_into_editor(target, present=False):
					self._draft = False
				popup.set_title(title, self._badge())
			else:
				popup.show_placeholder(_('This page has no content yet. Editing is disabled.'))
				popup.set_title(title, _('read-only'))
		else:
			popup.show_placeholder(target.reason or _('This link can not be previewed.'))
			popup.set_title(title)

		popup.set_status(self._status_text())
		popup.set_history(self.history, self.settings().wrap_history)

	def follow(self, href):
		"""Resolve against the page in this editor, never the main note."""
		if self.editor.page is None or not is_page_link(href):
			return False
		target = resolve_target(self.notebook, self.editor.page, href)
		if self.target and target.path == self.target.path and target.anchor == self.target.anchor:
			return False
		return self._switch(target)

	def travel(self, direction):
		index = self.history.destination(direction, self.settings().wrap_history)
		if index is None:
			return False
		visit = self.history.visits[index]
		target = resolve_target(self.notebook, self.host.page, ':' + visit.name)
		if not target.path or target.path.name != visit.name:
			return False
		return self._switch(target._replace(anchor=visit.anchor), index)

	def _switch(self, target, index=None):
		if (self._switching or self._inserting or self._shutdown or not self.is_visible()
				or self.controller.state == CLOSING or not self._allowed()):
			return False
		if target.kind not in (KIND_PAGE, KIND_MISSING):
			self.popup.set_status(target.reason or _('Cannot open this link.'))
			return False
		self._switching = True
		try:
			self.controller.popup_activated()
			if not self.save():
				self.report_save_failure()
				return False
			if self._shutdown or not self.is_visible():
				return False
			if self.editor.page is not None and self.editor.mode != MODE_SHARED:
				self.history.remember(self.editor.pageview.get_cursor_pos())
			self._release_menu()
			self.editor.detach()
			if index is None:
				self.history.visit(target.path.name, target.anchor)
				cursor = None
			else:
				self.history.index = index
				cursor = self.history.visits[index].cursor
			# Keep the original pointing rectangle, size, pin and editor.
			self._display(target)
			if self.editor.page is None:
				self.popup.back_button.grab_focus()
			else:
				pv = self.editor.pageview
				if cursor is not None and self.editor.mode != MODE_SHARED:
					self.editor.restore_cursor(cursor)
				pv.textview.grab_focus()
			return True
		finally:
			self._switching = False

	def _load_into_editor(self, target, present=True):
		popup = self.popup
		page = target.page
		mode = self._mode_for(page)
		try:
			if target.anchor:
				from .headings import ambiguous
				if ambiguous(page, target.anchor):
					popup.show_placeholder(_('Duplicate ID. Open the source page to remove the extra anchor.'))
					return False
			self.editor.ensure_pageview(popup.body)
			popup.show_editor()
			ok = self.editor.attach(page, target.anchor, mode)
		except Exception as err:
			logger.exception('HoverEdit: could not load %s', page.name)
			self.editor.detach()
			popup.show_placeholder(_('Could not load page:\n%s') % err)
			return False
		if not ok:
			self.editor.detach()
			popup.show_placeholder(_('Could not load page.'))
			return False
		self._ensure_child()
		if mode == MODE_EDIT and not self.editor.pageview.readonly:
			popup.insert_button.show()
			popup.detach_button.show()
		if present:
			popup.set_title(popup.title.get_tooltip_text() or page.name, self._badge())
			popup.set_status(self._status_text())
		return True

	def _badge(self):
		ed = self.editor
		if ed.page is None:
			return None
		if self._draft:
			return _('New page')
		if ed.anchor_note == 'section-snapshot':
			return _('section · read-only')
		if ed.anchor_note == 'missing' and not ed.pageview.readonly:
			return _('anchor missing')
		if ed.mode == MODE_SHARED:
			return _('open elsewhere, read-only') # T: badge in HoverEdit popup
		if ed.pageview is not None and ed.pageview.readonly:
			return _('read-only') # T: badge in HoverEdit popup
		return None

	def _status_text(self):
		if self.attachment:
			return self.attachment.status
		state = self.controller.state
		if self.editor.anchor_note == 'section-snapshot':
			return _('Read-only snapshot. Reopen to refresh.')
		if self.editor.anchor_note == 'missing' and not self._draft:
			return _('Anchor not found. Showing the page.')
		if self.editor.anchor_note == 'unscoped':
			return _('Heading located in the full page. Section zoom requires ZimFold and content.')
		if self.editor.page is not None and self.editor.mode == MODE_SHARED:
			return _('This page is open in another editor. Esc closes.')
		if self.editor.page is None:
			return _('Esc closes.')
		if self.editor.pageview is not None and self.editor.pageview.readonly:
			return _('Read-only. Esc closes.')
		if self._draft:
			return _('Type or insert to create this page. Ctrl+S saves the template.')
		if state == EDITING:
			return _('Editing - saved automatically. Esc closes.')
		if self.depth >= self.settings().max_depth:
			return _('Ctrl+hover opens links here. Esc closes.')
		return _('Click to edit. Ctrl+hover opens links here. Esc closes.')

	def hide(self):
		# A move through the popover can bypass TextView's link-leave
		# event. Recheck once on the next host motion in that case.
		href = self.controller.current
		self._recheck_href = href if href and not self.pointer_over_link(href) else None
		popup = self.popup
		focus_inside = False
		if popup is not None and isinstance(self.window, Gtk.Window):
			focus_inside = popup.contains(self.window.get_focus())
		if focus_inside and not self.root._changing_focus:
			try:
				self.root._changing_focus = True
				self.host.grab_focus()
				if self.parent and self.parent.controller.state == PREVIEW:
					self.parent.controller.popup_activated()
			finally:
				self.root._changing_focus = False
		if popup is not None:
			popup.hide()
		self._clear_attachment()
		self.editor.detach()
		self._release_menu()
		self.target = None
		self.history.clear()
		self._cycle = None
		self._draft = False
		self.pinned = False
		if popup:
			popup.set_pin(False)
		if self.parent:
			if self.parent.controller.state == EDITING and self.parent.popup:
				self.parent.popup.set_status(self.parent._status_text())
			self._arm_parent()
		else:
			self.plugin.release(self)

	def is_visible(self):
		return self.popup is not None and self.popup.is_visible()

	def save(self):
		# Never detach a parent underneath a child with unsaved edits.
		return self._close_children() and self.editor.save()

	def pointer_in_popup(self):
		return bool(self.pinned or (self.child and self.child.is_visible())
			or (self.popup is not None and self.popup.pointer_inside()))

	def pointer_over_link(self, href):
		tv = self.host.textview
		try:
			x, y = tv.get_pointer()
			alloc = tv.get_allocation()
			if not (0 <= x < alloc.width and 0 <= y < alloc.height):
				return False
			bx, by = tv.window_to_buffer_coords(Gtk.TextWindowType.TEXT, x, y)
			it = strip_boolean_result(tv.get_iter_at_location(bx, by))
			if it is None:
				return False
			link = tv.get_buffer().get_link_data(it)
			return link is not None and href_from_link(link) == href
		except Exception:
			return False

	def report_save_failure(self):
		if self.child and self.child.is_visible():
			self.popup.set_status(_('A child preview is still open. Check its save status.'))
			return
		popup = self.popup
		if popup is None:
			return
		popup.set_status(_('NOT SAVED - your edits are kept here. Fix the problem, then Ctrl+S or Esc.'))
		if not popup.is_visible():
			popup.re_present()

	def rescue(self):
		path = self.editor.rescue(open_window=not self.root._shutdown_app)
		if path and self.popup is not None:
			self.popup.set_status(_('Unsaved edits copied to %s') % path)

	_shutdown_app = False

	def state_changed(self, state):
		if self.popup is not None and state in (PREVIEW, EDITING):
			self.popup.set_status(self._status_text())

	# ------------------------------------------------------------------
	# popup callbacks

	def popup_enter(self):
		for level in (self, *self.ancestors()):
			ctl = level.controller
			if ctl.state == HOVER_PENDING and level.is_visible():
				ctl.link_leave()
			ctl.popup_enter()

	def popup_leave(self):
		self.controller.popup_leave()

	def popup_button_press(self):
		self.controller.popup_activated()

	def popup_closed(self):
		self.controller.popup_closed_externally()

	def _release_menu(self):
		menu, self._insert_menu = self._insert_menu, None
		if menu is not None:
			menu.destroy()

	def _can_insert(self):
		pv = self.editor.pageview
		page = self.editor.page
		return (not self._shutdown and self.is_visible() and self.controller.state != CLOSING
			and page is not None and pv is not None and pv.page is page
			and self.editor.mode == MODE_EDIT and not pv.readonly
			and not self.notebook.readonly and not page.readonly
			and self.settings().enable_editing and not self._host_readonly()
			and self.popup.body.get_visible())

	def insert_clicked(self):
		if not self._can_insert() or self._inserting:
			return
		from . import insertmenu
		self.controller.popup_activated()
		pv = self.editor.pageview
		target = self.target
		pv.textview.grab_focus()
		if self.target is not target or not self._can_insert():
			return
		self._release_menu()
		self._insert_menu = insertmenu.build_menu(pv, lambda key: self.insert_action(key, target))
		show_labels(self._insert_menu, self._get_bindings(pv))
		insertmenu.popup_at(self._insert_menu, self.popup.insert_button)

	def insert_action(self, name, target):
		# A native dialog can run a nested GTK loop. Recheck ownership
		# before accepting its result, even if this editor has been reused.
		def valid():
			return self.target is target and self._can_insert()
		if self._inserting or not valid():
			return False
		from . import insertmenu
		pv, page = self.editor.pageview, self.editor.page
		self.controller.popup_activated()
		self._inserting = True
		try:
			pv.textview.grab_focus()
			return insertmenu.invoke(pv, page, name, valid)
		except Exception as error:
			logger.exception('HoverEdit insert failed for %s', name)
			if valid():
				self.popup.set_status(_('Insert failed. %s') % error)
			return False
		finally:
			self._inserting = False
			if valid():
				pv.textview.grab_focus()

	def on_stored_page(self, notebook, page):
		for level in self.visible_levels():
			if level._draft and level.editor.page is page and page.source_file.exists():
				level._draft = False
				level.popup.set_title(level.popup.title.get_tooltip_text() or page.name, level._badge())
				level.popup.set_status(level._status_text())

	def close_clicked(self):
		self.controller.request_close()

	def detach_clicked(self):
		"""Commit this branch first, then hand the page to Zim's native window."""
		if not self._can_insert() or self._inserting:
			return None
		from .detached import open_window
		page = self.editor.page
		cursor = self.editor.pageview.get_cursor_pos()
		if self.plugin.is_page_displayed(page, self.notebook):
			return None
		if not self.controller.request_close():
			return None
		try:
			return open_window(self.notebook, page, self.navigation, cursor)
		except Exception:
			logger.exception('HoverEdit: failed to detach %s', page.name)
			from zim.gui.widgets import ErrorDialog
			ErrorDialog(self.window, _('Could not open a window for %s') % page.name).run()
			return None

	def open_clicked(self):
		if self.attachment:
			self.attachment.open_file()
			return
		target = self.target
		if target is None or target.path is None:
			return
		if self.root.controller.request_close():
			try:
				self.navigation.open_page(target.path, anchor=target.anchor, anchor_fail_silent=True)
			except TypeError: # older NavigationModel signature
				self.navigation.open_page(target.path, anchor=target.anchor)

	# ------------------------------------------------------------------
	# host editor signals

	def on_host_motion(self, textview, event):
		href, self._recheck_href = self._recheck_href, None
		if href and self.controller.pending is None and not self.is_visible() and self.pointer_over_link(href):
			self.on_link_enter(textview, {'href': href})
		return False

	def _cancel_follow(self):
		if self._follow_id is not None:
			self.controller.scheduler.source_remove(self._follow_id)
			self._follow_id = None

	def _start_follow(self, href):
		# This listener belongs to the source preview's child, including
		# at the nesting limit. It never needs a child editor for this path.
		self._cancel_follow()
		parent = self.parent
		if not parent or parent._switching or not parent.is_visible() or self._protected():
			return
		# Do not close a visible child just because Ctrl was pressed
		# on the way into that preview. Commit only after the dwell.
		if self.controller.state == HOVER_PENDING:
			self.controller.link_leave()
		origin = parent.target
		parent.controller.popup_enter()
		def activate():
			self._follow_id = None
			if (self._shutdown or not self.parent or not self.settings().enable_previews
					or parent.target is not origin or not parent.is_visible()
					or self._buttons_down or self._protected() or not self.pointer_over_link(href)):
				return False
			parent.follow(href)
			return False
		self._follow_id = self.controller.scheduler.timeout_add(self.settings().hover_delay_ms, activate)

	def on_link_enter(self, textview, link):
		self._recheck_href = None
		self._cancel_follow()
		href = href_from_link(link)
		settings = self.settings()
		file_link = ((settings.attachment_previews and attachment_link(href))
			or (settings.web_cards and web_link(href)))
		if ((not file_link and not is_page_link(href)) or self._protected() or not self.settings().enable_previews
				or (self.parent and self.parent._switching)):
			return
		ctrl, buttons = self._modifier_state()
		buttons = buttons or self._buttons_down
		state = int(_event_state(Gtk.get_current_event()) or 0)
		if self.parent and not file_link and ctrl and not buttons and not (state & int(Gdk.ModifierType.SHIFT_MASK)):
			self._start_follow(href)
		elif self._allowed():
			self.controller.link_enter(href, ctrl=ctrl, buttons=buttons)

	def on_link_leave(self, textview, link):
		self._cancel_follow()
		self.controller.link_leave()

	def on_host_enter_notify(self, widget, event):
		# Some backends only deliver an enter event when crossing
		# directly from a different popover onto a link.
		if self.parent and self._allowed() and not self._buttons_down:
			update = getattr(widget, 'update_cursor', None)
			if update and event.detail != Gdk.NotifyType.INFERIOR:
				update()
		return False

	def on_host_leave_notify(self, widget, event):
		self._cancel_follow()
		if event.detail != Gdk.NotifyType.INFERIOR:
			self.controller.host_leave()
		return False

	def on_host_button_press(self, widget, event):
		self._cancel_follow()
		self._buttons_down = True
		if not self.branch_pinned():
			self.controller.host_interaction()
		return False # never interfere with clicks (link navigation etc.)

	def on_host_button_release(self, widget, event):
		self._buttons_down = False
		return False

	def on_host_key_press(self, widget, event):
		keyval = event.keyval
		if keyval in _CTRL_KEYS:
			self.controller.ctrl_pressed()
			return False
		if keyval in _MODIFIER_KEYS:
			return False
		if keyval == _KEY_ESCAPE and self.is_visible():
			close_all = int(event.state) & int(Gdk.ModifierType.SHIFT_MASK)
			(self.root if close_all else self.deepest()).controller.request_close()
			return True
		if not self.branch_pinned():
			self.controller.host_interaction()
		return False

	def on_host_scroll(self, widget, event):
		self._cancel_follow()
		if self.controller.state != EDITING and not self.branch_pinned():
			self.controller.host_interaction()
		return False

	def on_host_drag_begin(self, *a):
		self._cancel_follow()
		self._buttons_down = False
		if not self.branch_pinned():
			self.controller.host_interaction()

	def on_host_page_changed(self, pageview, page):
		self.controller.request_close()
		self._recheck_href = None
		self.plugin.page_opened(page, self)

	def on_host_readonly_changed(self, pageview, readonly):
		if self.is_visible():
			self.controller.request_close()

	def on_preferences_changed(self, *a):
		self._cancel_follow()
		settings = self.settings()
		if not settings.enable_previews:
			self.controller.request_close()
			return
		for node in list(self.visible_levels()):
			if node.child:
				node.child._cancel_follow()
			node.popup.set_history(node.history, settings.wrap_history)
			enabled = settings.web_cards if getattr(node.attachment,'web',False) else settings.attachment_previews
			if node.depth > settings.max_depth or (node.attachment and not enabled):
				node.controller.request_close()
				return
			if node.editor.page is not None:
				if node.editor.mode != MODE_SHARED and node._mode_for(node.editor.page) != node.editor.mode:
					node.controller.request_close()
					return
				node._ensure_child()

	def on_objecttypes_changed(self, *a):
		'''A plugin providing inserted objects (tables, equations...) was
		enabled or disabled. Zim's own PageView reloads its page; we close
		the preview and refresh the last previewed page if it is safe.'''
		self._invalidate_bindings()
		self.controller.request_close()
		pv = self.editor.pageview
		page = getattr(pv, 'page', None) if pv is not None else None
		if page is None or not page.source_file.exists() or self.plugin.is_page_displayed(page, self.notebook):
			return
		try:
			buf = page.get_textbuffer()
			if not page.modified and (buf is None or not buf.get_modified()):
				page.reload_textbuffer()
		except Exception:
			logger.debug('Could not reload page after object types changed', exc_info=True)

	def on_notebook_before_change(self, notebook, path, *a):
		# Save before Zim moves/deletes pages or rewrites links in other
		# pages; Zim refuses to update pages that have unsaved changes.
		if self.is_visible():
			self.controller.request_close()

	def on_notebook_after_change(self, notebook, path, *a):
		target = self.target
		if target is not None and target.path is not None:
			if target.path == path or target.path.ischild(path):
				self.controller.request_close()

	# ------------------------------------------------------------------
	# host window signals

	def _focus_level(self, widget):
		return next((n for n in self.visible_levels() if n.popup.contains(widget)), None)

	def on_window_set_focus(self, window, widget):
		if self._changing_focus or widget is None or not self.is_visible():
			return
		if any(n._switching or n._inserting or n.controller.state == CLOSING for n in self.visible_levels()):
			return
		focused = self._focus_level(widget)
		if not focused and hasattr(widget, 'get_ancestor'):
			# Zim opens its own popover when an anchor icon is clicked.
			# Let the transient menu keep focus until it returns to us.
			menu = widget.get_ancestor(Gtk.Popover)
			if menu and self._focus_level(menu.get_relative_to()):
				return
		if focused:
			focused.controller.popup_activated()
		branch = focused.child if focused else self
		if branch and branch.is_visible() and not branch.branch_pinned():
			self._changing_focus = True
			try:
				branch.controller.focus_left_popup()
			finally:
				self._changing_focus = False

	def _extensions_changed(self, manager, obj):
		if obj is self.host and not self._shutdown:
			self._invalidate_bindings()
			for level in self.visible_levels():
				level.editor.sync_folds()

	def _invalidate_bindings(self, *args):
		self._bindings = None

	def _get_bindings(self, pv):
		if self.root._bindings is None:
			self.root._bindings = Bindings(pv)
		return self.root._bindings

	def _detached_key(self, pv, event):
		name = self._get_bindings(pv).lookup(pv, event)
		if not name:
			return False
		if name.startswith('object:') or name in ('hoveredit_insert_link', 'hoveredit_mark_block'):
			from . import insertmenu
			page = pv.page
			def valid():
				return (not self._shutdown and pv.page is page and not pv.readonly
					and not page.readonly and not self.notebook.readonly)
			if valid() and not self._inserting:
				self._inserting = True
				try:
					insertmenu.invoke(pv, page, name, valid)
				except Exception:
					from zim.errors import exception_handler
					exception_handler('HoverEdit: ' + name)
				finally:
					self._inserting = False
					if valid():
						pv.textview.grab_focus()
			return True
		action = pv.actiongroup.get_action(name)
		if action is not None and action.is_sensitive():
			action.activate()
			return True
		return False

	def on_window_key_release(self, window, event):
		if event.keyval in _CTRL_KEYS:
			for level in self.visible_levels():
				if level.child:
					level.child._cancel_follow()
		return False

	def on_window_key_press(self, window, event):
		focus = window.get_focus()
		host = self
		while host:
			if host.inline:
				for card in host.inline.cards.values():
					if card.draft and card.draft.tv is focus:
						if card.draft.key(event):
							return True
						return window.propagate_key_event(event)
			host = host.child
		if self.is_visible():
			for level in list(self.visible_levels()):
				child = level.child
				if child is None:
					continue
				if event.keyval not in _CTRL_KEYS:
					child._cancel_follow()
				elif not int(event.state) & int(Gdk.ModifierType.SHIFT_MASK):
					href = child.controller.candidate
					if href and not attachment_link(href) and not web_link(href) and not child.is_visible() and child._follow_id is None and child.pointer_over_link(href):
						child._start_follow(href)
		if getattr(window, '_hoveredit_detached', False) and window.get_focus() is self.host.textview:
			if self._detached_key(self.host, event):
				return True
		if not self.is_visible():
			return False
		focus = window.get_focus()
		node = self._focus_level(focus)
		if event.keyval == _KEY_ESCAPE and node:
			all_levels = bool(int(event.state) & int(Gdk.ModifierType.SHIFT_MASK))
			deepest = self.deepest()
			find_bar = getattr(node.editor.pageview, 'find_bar', None) if node else None
			if all_levels or node is not deepest or not (find_bar and find_bar.get_visible()):
				(self if all_levels else deepest).controller.request_close()
				return True
		if node is None:
			return False
		pv = node.editor.pageview
		if pv is not None:
			name = self._get_bindings(pv).lookup(pv, event)
			if name in ('history:back', 'history:forward'):
				node.travel(-1 if name == 'history:back' else 1)
				return True
		return node._editor_key(window, focus, event)

	def _editor_key(self, window, focus, event):
		pv = self.editor.pageview
		if pv is not None and focus is not None and (focus is pv or focus.is_ancestor(pv)):
			name = self._get_bindings(pv).lookup(pv, event)
			if name in ('hoveredit_insert_link', 'hoveredit_mark_block'):
				if focus is pv.textview:
					self.insert_action(name, self.target)
				return True
			if name and name.startswith('zimfold_'):
				if focus is pv.textview and self.editor.folds is not None:
					self.editor.folds.invoke(name)
				return True  # Never pass a popup fold through to the source.
			if name and name.startswith('object:'):
				if focus is pv.textview:
					self.insert_action(name, self.target)
				return True
			action = pv.actiongroup.get_action(name) if name else None
			if action is not None and action.is_sensitive():
				# Zim 0.77.2 reload_page() reloads even after a cancelled
				# save dialog. Never invoke it on a dirty or shared buffer.
				if action.get_name() == 'reload_page':
					if self.editor.mode != MODE_EDIT or pv.readonly:
						return True
					if not self.editor.save():
						self.report_save_failure()
						return True
					if self.editor.page is None or self.editor.page.modified:
						return True
				action.activate()
				return True

		if window.propagate_key_event(event):
			return True

		state = int(event.state)
		if state & _BLOCKING_MODS or _KEY_F1 <= event.keyval <= _KEY_F35:
			return True # swallow unhandled shortcuts
		return False # e.g. Tab focus navigation

	def on_window_close(self, window):
		self._shutdown_app = True
		try:
			if not self.controller.request_close():
				for level in reversed(list(self.visible_levels())):
					if level.editor.mode == MODE_EDIT:
						level.rescue()
		finally:
			self._shutdown_app = False

	def on_window_delete_event(self, window, event):
		return not self.controller.request_close()

	def on_host_destroy(self, *a):
		self._shutdown_app = True
		self.shutdown()

	# ------------------------------------------------------------------

	def shutdown(self):
		'''Final teardown: save, rescue if needed, release everything.'''
		if self._shutdown:
			return
		self._cancel_follow()
		if self.child:
			self.child.shutdown()
			self.child = None
		try:
			self.controller.shutdown(rescue=True)
		except Exception:
			logger.exception('HoverEdit: error during shutdown')
		self._shutdown = True
		if getattr(self, '_prepare_dialog', None) is not None:
			self._prepare_dialog.destroy()
		self._clear_attachment()
		if self.inline is not None:
			self.inline.close()
			self.inline = None
		self.disconnect_all()
		try:
			self.editor.destroy()
		except Exception:
			logger.debug('Error destroying editor', exc_info=True)
		self._release_menu()
		if self.popup is not None:
			self.popup.destroy()
			self.popup = None
		self.plugin.unregister(self)
