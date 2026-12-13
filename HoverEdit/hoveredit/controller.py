# Copyright 2026 HoverEdit contributors
# License: GPL-2.0-or-later (same as Zim)

'''Interaction state machine for hover previews.

This module is deliberately free of GTK and Zim imports. All side
effects go through two small interfaces so the logic can be unit
tested with a fake clock:

  scheduler:
	- C{timeout_add(ms, callback) -> source_id}  (callback returns False)
	- C{source_remove(source_id)}

  view:
	- C{show(href) -> bool}: (re)fill and display the popup for href;
	  False if nothing could be shown (old content, if any, stays)
	- C{hide()}: hide the popup (content already saved)
	- C{is_visible() -> bool}
	- C{save() -> bool}: make sure edits are stored; True when no unsaved
	  changes remain. May run a modal dialog (nested main loop).
	- C{pointer_in_popup() -> bool}
	- C{pointer_over_link(href) -> bool}
	- C{report_save_failure()}: tell the user the popup stays open
	- C{rescue()}: last resort when shutting down with unsaved changes
	- C{state_changed(state)}: notification hook (may be a no-op)

States (see ARCHITECTURE.md for the full transition table)::

	IDLE --link-enter--> HOVER_PENDING --delay--> PREVIEW --click--> EDITING
	  ^                      |   leave                |  leave+grace     |
	  +----------------------+  (cancel)              v                  |
	  +<------------------------------------------ CLOSING <-------------+
	                                               (save, then hide)
'''

import logging


logger = logging.getLogger('zim.plugins.hoveredit')


IDLE = 'IDLE'
HOVER_PENDING = 'HOVER_PENDING'
PREVIEW = 'PREVIEW'
EDITING = 'EDITING'
CLOSING = 'CLOSING'

STATES = (IDLE, HOVER_PENDING, PREVIEW, EDITING, CLOSING)


class HoverController(object):
	'''Owns the interaction state for one host editor.

	@ivar state: one of L{STATES}
	@ivar current: href shown in the popup (or None)
	@ivar pending: href waiting for the activation delay (or None)
	'''

	def __init__(self, view, scheduler, get_settings):
		'''
		@param view: object implementing the view interface (see module doc)
		@param scheduler: object implementing the scheduler interface
		@param get_settings: callable returning a L{prefs.Settings} tuple;
		called for every event so preference changes apply immediately
		'''
		self.view = view
		self.scheduler = scheduler
		self.get_settings = get_settings
		self.state = IDLE
		self.current = None
		self.pending = None
		self.candidate = None # link under the pointer (for the Ctrl mode)
		self._activation_id = None
		self._dismiss_id = None
		self._busy = False # True while view.show() runs (may nest main loop)
		self._closed_for_good = False

	# ------------------------------------------------------------------
	# helpers

	def _set_state(self, state):
		assert state in STATES
		if state != self.state:
			logger.debug('HoverEdit state %s -> %s', self.state, state)
			self.state = state
			try:
				self.view.state_changed(state)
			except Exception:
				logger.exception('Error in state_changed()')

	def _ignore_events(self):
		return self._busy or self._closed_for_good or self.state == CLOSING

	def _cancel_activation(self):
		if self._activation_id is not None:
			self.scheduler.source_remove(self._activation_id)
			self._activation_id = None
		self.pending = None

	def _cancel_dismiss(self):
		if self._dismiss_id is not None:
			self.scheduler.source_remove(self._dismiss_id)
			self._dismiss_id = None

	def _cancel_timers(self):
		self._cancel_activation()
		self._cancel_dismiss()

	def _start_dismiss(self):
		if self._dismiss_id is None:
			delay = self.get_settings().dismiss_delay_ms
			self._dismiss_id = self.scheduler.timeout_add(delay, self._on_dismiss_timeout)

	def _start_pending(self, href):
		self._cancel_activation()
		self._cancel_dismiss()
		self.pending = href
		delay = self.get_settings().hover_delay_ms
		self._activation_id = self.scheduler.timeout_add(delay, self._on_activation_timeout)
		self._set_state(HOVER_PENDING)

	def _fallback_state(self):
		'''State to return to when a pending activation is abandoned'''
		return PREVIEW if self.view.is_visible() else IDLE

	# ------------------------------------------------------------------
	# events from the host editor

	def link_enter(self, href, ctrl=False, buttons=False):
		'''Pointer entered a page link in the host editor.

		@param href: href of the link (already filtered to page links)
		@param ctrl: True when Ctrl is held
		@param buttons: True when a mouse button is held (selection/drag)
		'''
		if self._ignore_events() or self.state == EDITING:
			return
		settings = self.get_settings()
		if not settings.enable_previews:
			return

		self.candidate = href
		if self.view.is_visible() and href == self.current:
			# Back on the link that is already shown: keep it, never reopen
			self._cancel_activation()
			self._cancel_dismiss()
			self._set_state(PREVIEW)
			return

		if buttons or (settings.require_ctrl and not ctrl):
			if self.state == HOVER_PENDING:
				self._cancel_activation()
				self._set_state(self._fallback_state())
			return

		self._start_pending(href)

	def link_leave(self):
		'''Pointer left a link, or left the host editor widget'''
		self.candidate = None
		if self._ignore_events():
			return
		if self.state == HOVER_PENDING:
			self._cancel_activation()
			state = self._fallback_state()
			self._set_state(state)
			if state == PREVIEW:
				self._start_dismiss()
		elif self.state == PREVIEW:
			self._start_dismiss()

	host_leave = link_leave

	def ctrl_pressed(self):
		'''Ctrl was pressed in the host editor (for "Require Ctrl" mode)'''
		if self._ignore_events() or self.state in (EDITING, HOVER_PENDING):
			return
		settings = self.get_settings()
		if not (settings.enable_previews and settings.require_ctrl and self.candidate):
			return
		if self.view.is_visible() and self.candidate == self.current:
			return
		self._start_pending(self.candidate)

	def host_interaction(self):
		'''Click, typing, scrolling or drag in the host editor.
		Cancels a pending activation and dismisses an unedited preview.
		An active editor is closed via L{focus_left_popup()} instead.
		'''
		if self._ignore_events():
			return
		if self.state == HOVER_PENDING:
			self._cancel_activation()
			if self.view.is_visible():
				self.close()
			else:
				self._set_state(IDLE)
		elif self.state == PREVIEW:
			self.close()

	def popup_enter(self):
		if self._ignore_events():
			return
		if self.state in (PREVIEW, HOVER_PENDING):
			self._cancel_dismiss()

	def popup_leave(self):
		if self._ignore_events():
			return
		if self.state == PREVIEW:
			self._start_dismiss()

	def popup_activated(self):
		'''User clicked into / focused the popup: switch to editing'''
		if self._ignore_events():
			return
		if self.state in (PREVIEW, HOVER_PENDING) and self.view.is_visible():
			self._cancel_timers()
			self._set_state(EDITING)

	def focus_left_popup(self):
		'''Keyboard focus moved to another widget of the host window
		(e.g. the user clicked elsewhere). Closes the popup - after saving
		- unless saving fails.'''
		if self._ignore_events():
			return
		if self.state in (EDITING, PREVIEW):
			self.close()
		elif self.state == HOVER_PENDING:
			self.host_interaction()

	def request_close(self):
		'''Escape, close button, host navigation, plugin changes...
		@returns: True when the popup is closed (or was not open)
		'''
		if self._busy or self.state == CLOSING:
			return False
		self._cancel_activation()
		if self.view.is_visible() or self.state in (PREVIEW, EDITING):
			return self.close()
		self._set_state(IDLE)
		return True

	def popup_closed_externally(self):
		'''GTK hid the popup on its own (e.g. host widget unmapped).
		Edits must still be saved; if that fails the view re-shows the
		popup in L{report_save_failure()}.
		'''
		if self._busy or self.state in (CLOSING, IDLE):
			return
		self.close()

	# ------------------------------------------------------------------
	# timers

	def _on_activation_timeout(self):
		self._activation_id = None
		href, self.pending = self.pending, None
		if self.state != HOVER_PENDING or href is None or self._closed_for_good:
			return False
		if not self.get_settings().enable_previews:
			self._set_state(self._fallback_state())
			return False
		if self.view.is_visible() and href == self.current:
			self._set_state(PREVIEW)
			return False

		self._busy = True
		try:
			ok = self.view.show(href)
		except Exception:
			logger.exception('HoverEdit: failed to show preview for %r', href)
			ok = False
		finally:
			self._busy = False

		if ok:
			self.current = href
			self._set_state(PREVIEW)
			if not self.view.pointer_over_link(href) and not self.view.pointer_in_popup():
				# Pointer moved away while the page was loading
				self._start_dismiss()
		else:
			self._set_state(self._fallback_state())
		return False # one-shot

	def _on_dismiss_timeout(self):
		self._dismiss_id = None
		if self.state != PREVIEW or self._busy:
			return False
		if self.view.pointer_in_popup():
			return False # wait for the next leave event
		if self.current is not None and self.view.pointer_over_link(self.current):
			return False
		self.close()
		return False # one-shot

	# ------------------------------------------------------------------
	# closing

	def close(self):
		'''Save edits (if any) and hide the popup.

		If saving fails the popup stays open in EDITING state so the
		edited content remains visible and recoverable.
		@returns: True when closed
		'''
		if self.state == CLOSING:
			return False
		if not self.view.is_visible() and self.state in (IDLE, HOVER_PENDING):
			self._cancel_timers()
			self._set_state(IDLE)
			return True

		self._set_state(CLOSING)
		self._cancel_timers()
		try:
			saved = self.view.save()
		except Exception:
			logger.exception('HoverEdit: exception while saving')
			saved = False

		if not saved:
			logger.warning('HoverEdit: save failed, keeping editor open')
			self._set_state(EDITING)
			try:
				self.view.report_save_failure()
			except Exception:
				logger.exception('Error in report_save_failure()')
			return False

		try:
			self.view.hide()
		finally:
			self.current = None
			self.pending = None
			self._set_state(IDLE)
		return True

	def shutdown(self, rescue=True):
		'''Final close: plugin disabled, window closing.

		Tries a normal close (with save). If unsaved changes remain and
		C{rescue} is True, the view's rescue() hook is called so the
		content is never silently dropped.
		@returns: True when everything was saved
		'''
		self._cancel_timers()
		ok = True
		if self.view.is_visible() or self.state in (PREVIEW, EDITING):
			ok = self.close()
			if not ok:
				if rescue:
					try:
						self.view.rescue()
					except Exception:
						logger.exception('HoverEdit: rescue failed')
				self._set_state(CLOSING)
				try:
					self.view.hide()
				except Exception:
					logger.exception('HoverEdit: hide failed')
		self._closed_for_good = True
		self.current = None
		self.candidate = None
		self.state = IDLE
		return ok
