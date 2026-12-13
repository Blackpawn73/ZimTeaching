# Copyright 2026 HoverEdit contributors
# License: GPL-2.0-or-later
"""Save native page windows even when the owner closes before autosave."""
import logging
from .recovery import write_recovery_copy

logger = logging.getLogger('zim.plugins.hoveredit')


def _save(window):
	try:
		window.pageview.save_changes()
		return not window.page.modified
	except Exception:
		logger.exception('HoverEdit: failed to save detached page %s', window.page.name)
		return False


def _owner_closing(owner, window):
	# A native secondary PageWindow uses the main window for navigation.
	# Flush before the application can exit, even with no GTK loop left.
	if not _save(window):
		write_recovery_copy(window.page, window.notebook)
	window.close()


def open_window(notebook, page, navigation, cursor):
	from zim.gui.mainwindow import PageWindow
	window = PageWindow(notebook, page, navigation)
	window._hoveredit_detached = True
	# These handlers live as long as the native window, including if
	# HoverEdit is disabled while it is still open.
	window.connect('delete-event', lambda w, _event: not _save(w))
	owner = getattr(navigation, 'window', None)
	if owner is not None:
		hid = owner.connect('close', _owner_closing, window)
		def disconnect_owner(*args):
			if owner.handler_is_connected(hid):
				owner.disconnect(hid)
		window.connect('destroy', disconnect_owner)
	window.present()
	buf = window.pageview.textview.get_buffer()
	buf.place_cursor(buf.get_iter_at_offset(min(cursor, buf.get_char_count())))
	window.pageview.scroll_cursor_on_screen()
	window.pageview.grab_focus()
	return window
