# Copyright 2026 HoverEdit contributors
# License: GPL-2.0-or-later (same as Zim)

'''Editor lifecycle and saving: one native Zim L{PageView} per host
window, re-used for every preview.

Why one re-used PageView?
  C{PageView.__init__} connects handlers to the notebook, the global
  preferences, the style config and C{PluginManager.insertedobjects}
  and never disconnects them. A new PageView per hover would therefore
  leak one editor per preview. We create a single instance lazily and
  release those handlers explicitly when the extension is torn down.

Why is saving safe?
  Zim keeps exactly one L{Page} object per page name while it is in use
  (C{Notebook._page_cache}) and the Page owns its C{TextBuffer}
  (C{Page.get_textbuffer()}). Every view of a page - main window,
  secondary window, this preview - edits the same buffer, so there are
  never two diverging copies in memory. Writing goes through
  C{PageView.save_changes()} -> C{Notebook.store_page()} which updates
  the index (backlinks) and uses etag checks
  (C{File.writelines_with_etag}) to refuse overwriting a file that
  changed on disk. Failures show Zim's own "Could not save page" dialog
  with "Save Copy" / "Discard" options.
'''

import logging

from gi.repository import GLib

from zim.gui.pageview import PageView, TextBuffer # TextBuffer re-exported since 0.76; defined there before

from .resolver import has_loaded_buffer
from .compat import release_zim_signal_handlers
from .recovery import write_recovery_copy


logger = logging.getLogger('zim.plugins.hoveredit')


# ----------------------------------------------------------------------
# Selection preservation for buffers shared with another view

def _save_selection(buffer):
	insert = buffer.get_iter_at_mark(buffer.get_insert())
	bound = buffer.get_iter_at_mark(buffer.get_selection_bound())
	return (
		buffer.create_mark(None, insert, True),
		buffer.create_mark(None, bound, True),
	)


def _restore_selection(buffer, marks):
	insert_mark, bound_mark = marks
	try:
		if insert_mark.get_deleted() or bound_mark.get_deleted():
			return
		buffer.select_range(
			buffer.get_iter_at_mark(insert_mark),
			buffer.get_iter_at_mark(bound_mark),
		)
	except Exception:
		logger.debug('Could not restore selection', exc_info=True)


def _delete_marks(buffer, marks):
	for mark in marks:
		try:
			if not mark.get_deleted():
				buffer.delete_mark(mark)
		except Exception:
			pass


# ----------------------------------------------------------------------

MODE_EDIT = 'edit'           # editable (if page and notebook allow it)
MODE_READONLY = 'readonly'   # editing disabled by preference/host
MODE_SHARED = 'shared'       # page is open in another view: read-only,
                             # clicks never move the shared cursor


class PageEditor(object):
	'''Wraps one native PageView used inside the popup.

	@ivar pageview: the PageView (created lazily by L{ensure_pageview()})
	@ivar page: the attached L{Page} or None
	@ivar mode: one of MODE_EDIT, MODE_READONLY, MODE_SHARED
	'''

	def __init__(self, notebook, navigation):
		self.notebook = notebook
		self.navigation = navigation
		self.pageview = None
		self.folds = None
		self.anchor_note = None
		self.page = None
		self.mode = MODE_READONLY
		self._shared_buffer = None
		self._shared_marks = None
		self._scroll_source = None

	# -- creation / destruction

	def ensure_pageview(self, container):
		'''Create the PageView on first use and pack it in C{container}.
		The container must already be inside the host window so
		C{PageView} can hook into the window's focus tracking.
		'''
		if self.pageview is not None:
			return self.pageview

		pv = PageView(self.notebook, self.navigation)
		# NOTE: PageView is @extendable(register_after_init=False) and we
		# deliberately never call PluginManager.register_new_extendable()
		# on it: no plugin extensions (including our own) attach to the
		# preview. HoverSession manages its children directly. Plugins that
		# assume a main window are not attached.

		# PageView reloads its page when inserted-object plugins change;
		# that handler is unsafe for a detached or read-only preview. We
		# handle that event ourselves (see session.on_objecttypes_changed).
		try:
			from zim.plugins import PluginManager
			release_zim_signal_handlers(
				PluginManager.insertedobjects,
				(pv,) # only the PageView method, keep the action manager
			)
		except Exception:
			logger.debug('Could not release insertedobjects handler', exc_info=True)

		# In shared mode the buffer (and its cursor) belongs to another
		# editor: clicks only focus the preview, they never move the cursor
		pv.textview.connect('button-press-event', self._on_preview_button_press)

		container.pack_start(pv, True, True, 0)
		pv.show_all()
		self.pageview = pv
		return pv

	def release_folds(self):
		folds, self.folds = self.folds, None
		if folds is not None:
			try:
				folds.destroy()
			except Exception:
				logger.exception('HoverEdit could not remove popup folding controls')

	def sync_folds(self):
		# A shared buffer belongs to a different window. Its cursor and
		# hidden tags must stay under that window's control.
		if self.page is None or self.pageview is None or self.mode == MODE_SHARED:
			self.release_folds()
			return
		try:
			from zim.plugins import PluginManager
			plugin = PluginManager.get('zimfold')
			if self.folds is not None and self.folds.plugin is plugin and not self.folds.dead:
				return
			self.release_folds()
			attach = getattr(plugin, 'attach_popup', None)
			if attach is not None:
				self.folds = attach(self.pageview)
		except Exception:
			logger.exception('HoverEdit could not enable optional folding controls')

	def _on_preview_button_press(self, textview, event):
		if self.mode == MODE_SHARED and self.page is not None:
			textview.grab_focus()
			return True # block cursor placement / selection in the shared buffer
		return False

	def destroy(self):
		'''Release the PageView and all global handlers it registered'''
		self._cancel_scroll()
		self.detach()
		pv, self.pageview = self.pageview, None
		if pv is None:
			return
		owners = [pv, getattr(pv, '_insertedobject_manager', None)]
		owners = tuple(o for o in owners if o is not None)
		try:
			from zim.plugins import PluginManager
			from zim.config import ConfigManager
			emitters = [
				self.notebook,
				PluginManager.insertedobjects,
				getattr(pv, 'preferences', None),
				getattr(pv, 'text_style', None),
				ConfigManager.preferences['GtkInterface'],
			]
			n = sum(release_zim_signal_handlers(e, owners) for e in emitters if e is not None)
			logger.debug('HoverEdit released %i PageView handlers', n)
		except Exception:
			logger.debug('Could not release PageView handlers', exc_info=True)
		try:
			pv._save_page_handler.cancel_autosave()
		except Exception:
			pass
		try:
			pv.destroy()
		except Exception:
			logger.debug('Error destroying PageView', exc_info=True)

	# -- attach / detach

	def attach(self, page, anchor=None, mode=MODE_EDIT):
		'''Show C{page} in the editor.
		@returns: True on success
		'''
		pv = self.pageview
		assert pv is not None, 'call ensure_pageview() first'
		self.detach()
		self._cancel_scroll()

		# Pre-parse outside PageView so a corrupt page gives a placeholder
		# instead of PageView's modal error dialog. Only when no buffer
		# exists: Page.get_parsetree() on a loaded buffer would reset its
		# modified flag as a side effect.
		if not has_loaded_buffer(page):
			page.get_parsetree() # may raise -> caller shows placeholder

		self.mode = mode
		pv.set_readonly(mode != MODE_EDIT)

		cursor = None
		if mode == MODE_SHARED:
			buf = page.get_textbuffer()
			if buf is not None and anchor:
				try:
					from .headings import locate, SectionPage
					it, line = locate(buf, anchor)
					if line is not None:
						clip = SectionPage(self.notebook, page, buf, line)
						pv.set_page(clip, cursor=0)
						self.page = page
						self.anchor_note = 'section-snapshot'
						return pv.get_sensitive()
				except Exception:
					logger.warning('Could not isolate a shared heading', exc_info=True)
			if buf is not None:
				self._shared_buffer = buf
				self._shared_marks = _save_selection(buf)
				cursor = buf.get_iter_at_mark(buf.get_insert()).get_offset()

		pv.set_page(page, cursor=cursor)
		self.page = page

		if self._shared_marks:
			# set_page() placed the (shared) cursor, put it back at once
			_restore_selection(self._shared_buffer, self._shared_marks)

		if pv.page is not page or not pv.get_sensitive():
			# PageView could not load the buffer (it already showed its
			# own error dialog)
			return False

		self.sync_folds()
		if mode == MODE_SHARED:
			self._scroll_without_cursor(anchor)
		elif anchor:
			self._focus_anchor(anchor)
		return True

	def _focus_anchor(self, anchor):
		from .headings import locate
		pv = self.pageview
		buf = pv.textview.get_buffer()
		it, line = locate(buf, anchor)
		if it is None:
			self.anchor_note = 'missing'
			return
		if line is not None:
			m = getattr(self.folds, 'model', None)
			if m is not None and hasattr(m, 'zoom'):
				m.sync()
				if any(item.line == line and item.kind == 'heading' for item in m.items):
					m.zoom.focus(line)
					self.folds.queue_layout()
					return
			self.anchor_note = 'unscoped'
			buf.place_cursor(buf.get_iter_at_line(line))
			pv.scroll_cursor_on_screen()
		else:
			pv.navigate_to_anchor(anchor, fail_silent=True)

	def restore_cursor(self, offset):
		"""Never let an obsolete history offset undo a newly resolved zoom."""
		pv = self.pageview
		buf = pv.textview.get_buffer()
		it = buf.get_iter_at_offset(max(0, min(offset, buf.get_char_count())))
		m = getattr(self.folds, 'model', None)
		if m and m.zoom.root and (m.zoom.outside(it) or it.has_tag(m.tag)):
			return
		if self.anchor_note == 'missing':
			return
		buf.place_cursor(it)
		pv.scroll_cursor_on_screen()

	def detach(self):
		'''Disconnect the PageView from the current page buffer.

		Leaves the Page object untouched (the notebook cache and other
		views keep using it). Callers must save first.
		'''
		self._cancel_scroll()
		self.anchor_note = None
		self.release_folds()
		pv = self.pageview
		if pv is not None:
			buf = pv.textview.get_buffer()
			for hid in getattr(pv, '_buffer_signals', ()):
				try:
					buf.disconnect(hid)
				except Exception:
					pass
			try:
				pv._buffer_signals = ()
			except Exception:
				pass
			try:
				# TextView.set_buffer() connects this and never disconnects
				buf.disconnect_by_func(pv.textview.on_insert_object)
			except Exception:
				pass
			try:
				pv._save_page_handler.cancel_autosave()
			except Exception:
				pass
			if self.page is not None:
				blank = TextBuffer(None, None)
				pv.textview.set_buffer(blank)
				try:
					blank.disconnect_by_func(pv.textview.on_insert_object)
				except Exception:
					pass

		if self._shared_marks and self._shared_buffer is not None:
			_restore_selection(self._shared_buffer, self._shared_marks)
			_delete_marks(self._shared_buffer, self._shared_marks)
		self._shared_marks = None
		self._shared_buffer = None
		# NOTE: PageView.page intentionally keeps pointing to the last page.
		# Setting it to None would make the next set_page() re-run
		# PageView's one-time "connect to window focus" hook and stack
		# duplicate handlers. With the buffer signals and the autosave
		# timer disconnected above, the stale reference is inert.
		self.page = None

	# -- scrolling without moving the cursor (shared buffers)

	def _cancel_scroll(self):
		if self._scroll_source is not None:
			GLib.source_remove(self._scroll_source)
			self._scroll_source = None

	def _scroll_without_cursor(self, anchor):
		def do_scroll():
			self._scroll_source = None
			pv = self.pageview
			if pv is None or self.page is None:
				return False
			buf = pv.textview.get_buffer()
			it = None
			if anchor:
				try:
					it = buf.find_anchor(anchor)
				except Exception:
					it = None
			if it is None:
				it = buf.get_start_iter()
			mark = buf.create_mark(None, it, True)
			pv.textview.scroll_to_mark(mark, 0.0, True, 0.0, 0.0)
			buf.delete_mark(mark) # GTK queues its own copy of the mark
			return False

		do_scroll()
		# PageView re-scrolls to the cursor ~100 ms after loading pages
		# with embedded objects (_hack_on_inserted_tree); repeat after it.
		self._scroll_source = GLib.timeout_add(180, do_scroll)

	# -- saving

	def save(self):
		'''Store pending edits using Zim's own save path.

		Shows Zim's "Could not save page" dialog on failure (Save Copy /
		Discard / Cancel).
		@returns: True when no unsaved changes remain
		'''
		page = self.page
		if page is None or self.mode != MODE_EDIT:
			return True
		if not page.modified:
			return True
		pv = self.pageview
		try:
			# Like Zim's own autosave: snapshot the buffer into the page's
			# parse tree first. This clears the buffer's "modified" flag
			# (page.modified stays set until the store succeeds) and avoids
			# PageView's "page changed while buffer changed" log noise.
			page.get_parsetree()
		except Exception:
			logger.debug('get_parsetree() failed before save', exc_info=True)
		try:
			if pv is not None and not pv.readonly:
				pv.save_changes()
			else:
				# Editor was switched to read-only after editing; Zim's
				# SavePageHandler refuses read-only views, store directly
				self.notebook.store_page(page)
		except Exception:
			logger.exception('HoverEdit: error while saving %s', page.name)
		try:
			self.notebook.wait_for_store_page_async()
		except Exception:
			logger.debug('wait_for_store_page_async failed', exc_info=True)
		return not page.modified

	def rescue(self, open_window=True):
		'''Last resort when the editor must go away with unsaved changes.

		1. Write a recovery copy (Zim's own serializer, outside the
		   notebook folder - notebook files are never touched here)
		2. Optionally open the page in a regular Zim window. It shares the
		   in-memory buffer, so the edits stay visible and Zim's own
		   autosave keeps retrying. (Not used while the application is
		   shutting down.)
		@returns: path of the recovery file or None
		'''
		page = self.page
		if page is None or not page.modified:
			return None
		path = write_recovery_copy(page, self.notebook)
		if open_window:
			try:
				self.navigation.open_page(page, new_window=True)
			except Exception:
				logger.warning('Could not open rescue window', exc_info=True)
		return path
