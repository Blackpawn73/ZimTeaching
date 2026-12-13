'''Fake zim.gui.pageview / zim.gui.widgets for the glue simulation.

Models the parts of Zim 0.77.2's PageView that HoverEdit depends on,
including its quirks (studied in zim/gui/pageview/__init__.py):
  - set_page() gets the buffer from Page.get_textbuffer() (shared
    between views) and places the cursor (moves the shared cursor)
  - set_page() runs the "connect to window set-focus" hook only while
    self.page is None
  - _update_readonly() makes all actions sensitive (focus independent)
  - the window "set-focus" hook makes actions sensitive only while the
    PageView's own TextView has focus
  - save_changes() -> Notebook.store_page(); on failure Zim shows a
    dialog; the simulation assumes the user pressed "Cancel"
  - __init__ connects handlers to the notebook and to
    PluginManager.insertedobjects that are never disconnected
The Page objects, the notebook, the index and the file storage are the
real Zim objects.
'''

import sys
import types

from gi.repository import Gtk # the fake from fakegi

from zim.plugins import ExtensionBase, PluginManager


class Iter(object):
	def __init__(self, offset, link=None):
		self.offset = offset
		self.link = link

	def get_offset(self):
		return self.offset


class Mark(object):
	def __init__(self, offset, name=None):
		self.offset = offset
		self.name = name
		self.deleted = False

	def get_deleted(self):
		return self.deleted


class TextBuffer(Gtk.Widget):
	SIGNALS = {'modified-changed', 'insert-objectanchor', 'mark-set', 'end-insert-tree'}
	instances = 0

	def __init__(self, notebook, page, parsetree=None):
		Gtk.Widget.__init__(self)
		TextBuffer.instances += 1
		self.notebook = notebook
		self.page = page
		self.tree = parsetree
		self._modified = False
		self._insert = Mark(0, 'insert')
		self._bound = Mark(0, 'selection_bound')
		self.marks = []

	@property
	def hascontent(self):
		return bool(self.tree is not None and self.tree.hascontent)

	# modified flag
	def get_modified(self):
		return self._modified

	def set_modified(self, v):
		if v != self._modified:
			self._modified = v
			self.emit('modified-changed')

	# content
	def get_parsetree(self):
		return self.tree

	def set_parsetree(self, tree, showing_template=False):
		self.tree = tree

	def clear(self):
		self.tree = None

	def text(self):
		from zim.formats import get_format
		return ''.join(get_format('wiki').Dumper().dump(self.tree)) if self.tree else ''

	def user_append(self, text):
		'''Simulate typing at the end of the buffer'''
		from zim.formats import get_format
		self.tree = get_format('wiki').Parser().parse(self.text() + text)
		self.set_modified(True)

	# marks / cursor
	def get_insert(self):
		return self._insert

	def get_selection_bound(self):
		return self._bound

	def get_iter_at_mark(self, mark):
		return Iter(mark.offset)

	def get_start_iter(self):
		return Iter(0)

	def create_mark(self, name, it, left_gravity):
		m = Mark(it.offset, name)
		self.marks.append(m)
		return m

	def delete_mark(self, mark):
		mark.deleted = True
		if mark in self.marks:
			self.marks.remove(mark)

	def place_cursor(self, it):
		self._insert.offset = it.offset
		self._bound.offset = it.offset

	def select_range(self, ins, bound):
		self._insert.offset = ins.offset
		self._bound.offset = bound.offset

	def get_link_data(self, it):
		return it.link

	def get_bounds(self):
		return self.get_start_iter(), Iter(len(self.text()))

	def iter_anchors_for_range(self, start, end):
		import re
		for m in re.finditer(r'{{id: (\w[\w-]+)}}', self.text()[start.offset:end.offset]):
			yield Iter(start.offset + m.start()), m.group(1)

	def find_anchor(self, name):
		text = self.text()
		if ('{{id: %s}}' % name) in text:
			return Iter(text.index('{{id: %s}}' % name))
		return None


class TextView(Gtk.Widget):
	SIGNALS = {'link-enter', 'link-leave', 'link-clicked'}

	def __init__(self):
		Gtk.Widget.__init__(self)
		self.buffer = TextBuffer(None, None)
		self.editable = True
		self.scrolled_to = []
		self.hover_link = None # link data under the pointer (simulation)

	def get_buffer(self):
		return self.buffer

	def set_buffer(self, buffer):
		self.buffer = buffer
		buffer.connect('insert-objectanchor', self.on_insert_object) # never disconnected (as in Zim)

	def on_insert_object(self, *a):
		pass

	def set_editable(self, v):
		self.editable = v

	def window_to_buffer_coords(self, wtype, x, y):
		return (x, y)

	def buffer_to_window_coords(self, wtype, x, y):
		return (x, y)

	def get_iter_at_location(self, x, y):
		return (True, Iter(0, self.hover_link))

	def get_line_yrange(self, it):
		return (0, 18)

	def scroll_to_mark(self, mark, margin, use_align, xalign, yalign):
		self.scrolled_to.append(mark.offset)


class _SaveHandler(object):
	def __init__(self):
		self.autosave_cancelled = 0

	def cancel_autosave(self):
		self.autosave_cancelled += 1


class PageView(Gtk.Box):
	SIGNALS = {'page-changed', 'readonly-changed', 'textbuffer-changed', 'modified-changed'}
	instances = 0

	def __init__(self, notebook, navigation):
		Gtk.Box.__init__(self)
		PageView.instances += 1
		self.__zim_extension_objects__ = []
		self.__zim_extension_bases__ = (PageViewExtension,)
		self._zim_extendable_registered = False
		self.notebook = notebook
		self.navigation = navigation
		self.page = None
		self.readonly = True
		self._readonly_set = False
		self._buffer_signals = ()
		self.textview = TextView()
		self.add(self.textview)
		self.find_bar = Gtk.Widget()
		self.find_bar.set_no_show_all(True) # as Zim's FindBar while hidden
		self.add(self.find_bar)
		self._save_page_handler = _SaveHandler()
		self.log = []
		self.save_dialogs = 0
		self.focus_hooks = 0

		def make(name):
			return lambda: self.log.append(name)

		self.actiongroup = Gtk.ActionGroup([
			Gtk.Action('undo', make('undo'), '<Primary>z'),
			Gtk.Action('redo', make('redo'), '<Primary><shift>z'),
			Gtk.Action('copy', make('copy'), '<Primary>c'),
			Gtk.Action('save_page', self.save_page, '<Primary>s'),
			Gtk.Action('toggle_format_strong', make('bold'), '<Primary>b'),
		])

		# Handlers Zim's PageView never disconnects
		def assert_not_modified(page, *a):
			if page == self.page and self.textview.get_buffer().get_modified():
				raise AssertionError('BUG: page changed while buffer changed as well')

		for s in ('store-page', 'delete-page', 'move-page'):
			self.notebook.connect(s, assert_not_modified)
		PluginManager.insertedobjects.connect('changed', self.on_insertedobjecttypemap_changed)

	def on_insertedobjecttypemap_changed(self, *a):
		self.save_changes()
		self.page.reload_textbuffer()

	def _create_textbuffer(self, parsetree=None):
		return TextBuffer(self.notebook, self.page, parsetree=parsetree)

	def _connect_focus_event(self):
		window = self.get_toplevel()
		if window is not None and window is not self:
			self.focus_hooks += 1

			def set_actiongroup_sensitive(window, widget):
				self._set_menuitems_sensitive(widget is self.textview)

			window.connect('set-focus', set_actiongroup_sensitive)

	def _set_menuitems_sensitive(self, sensitive):
		for a in self.actiongroup.list_actions():
			a.set_sensitive(sensitive)

	def set_page(self, page, cursor=None):
		if self.page is None:
			self._connect_focus_event()
		prev = self.textview.get_buffer()
		for hid in self._buffer_signals:
			prev.disconnect(hid)
		self._buffer_signals = ()
		self.page = page
		buffer = page.get_textbuffer(self._create_textbuffer)
		self.textview.set_buffer(buffer)
		buffer.place_cursor(Iter(cursor if cursor is not None else 0))
		self._buffer_signals = (
			buffer.connect('modified-changed', lambda o: None),
			buffer.connect('mark-set', lambda *a: None),
		)
		self._update_readonly()
		self.emit('page-changed', page)

	def set_readonly(self, readonly):
		self._readonly_set = readonly
		self._update_readonly()
		self.emit('readonly-changed', readonly)

	def _update_readonly(self):
		self.readonly = (self._readonly_set or self.page is None
			or self.notebook.readonly or self.page.readonly)
		self.textview.set_editable(not self.readonly)
		self._set_menuitems_sensitive(True) # quirk of the real PageView

	def save_changes(self, write_if_not_modified=False):
		if write_if_not_modified or self.page.modified:
			try:
				if self.readonly:
					raise AssertionError('BUG: can not save page when UI is read-only')
				self.notebook.store_page(self.page)
			except Exception:
				self.save_dialogs += 1 # SavePageErrorDialog, user pressed Cancel
		self.notebook.wait_for_store_page_async()

	def save_page(self):
		self.save_changes(write_if_not_modified=True)

	def navigate_to_anchor(self, name, select_line=False, fail_silent=False):
		buf = self.textview.get_buffer()
		it = buf.find_anchor(name)
		if it is not None:
			buf.place_cursor(it)

	def grab_focus(self):
		self.textview.grab_focus()


class PageViewExtension(ExtensionBase):
	'''Same contract as zim.gui.pageview.PageViewExtension'''

	def __init__(self, plugin, pageview):
		ExtensionBase.__init__(self, plugin, pageview)
		self.pageview = pageview
		self.navigation = pageview.get_toplevel().navigation


def strip_boolean_result(ret):
	if isinstance(ret, tuple) and len(ret) == 2 and isinstance(ret[0], bool):
		return ret[1] if ret[0] else None
	return ret


class Navigation(object):
	'''Like zim.gui.navigation.NavigationModel for one MainWindow'''

	def __init__(self, window):
		self.window = window
		self.new_windows = []

	def open_page(self, path, anchor=None, new_window=False, anchor_fail_silent=False):
		if new_window:
			self.new_windows.append(path.name)
			return
		self.window.open_page(path)


class MainWindow(Gtk.Window):
	SIGNALS = {'close'}

	def __init__(self, notebook, pagename):
		Gtk.Window.__init__(self)
		from zim.notebook import Path
		self.notebook = notebook
		self.navigation = Navigation(self)
		self.pageview = PageView(notebook, self.navigation)
		self.add(self.pageview)
		self.pageview.set_readonly(False)
		self.pageview.set_page(notebook.get_page(Path(pagename)))
		self.pageview.grab_focus()
		self.accelerators = {} # window-level shortcuts (e.g. other plugins)
		PluginManager.register_new_extendable(self.pageview)

	def open_page(self, path):
		pv = self.pageview
		pv.save_changes()
		if pv.page.modified:
			return False
		pv.set_page(self.notebook.get_page(path))
		pv.grab_focus()

	def close(self):
		self.pageview.save_changes()
		self.visible = False
		self.emit('close')


def install():
	gui = types.ModuleType('zim.gui')
	gui.__path__ = []
	pageview = types.ModuleType('zim.gui.pageview')
	pageview.__path__ = []
	textbuffer = types.ModuleType('zim.gui.pageview.textbuffer')
	widgets = types.ModuleType('zim.gui.widgets')
	pageview.PageView = PageView
	pageview.PageViewExtension = PageViewExtension
	pageview.TextBuffer = TextBuffer
	pageview.textbuffer = textbuffer
	textbuffer.TextBuffer = TextBuffer
	widgets.strip_boolean_result = strip_boolean_result
	gui.pageview = pageview
	gui.widgets = widgets
	sys.modules['zim.gui'] = gui
	sys.modules['zim.gui.pageview'] = pageview
	sys.modules['zim.gui.pageview.textbuffer'] = textbuffer
	sys.modules['zim.gui.widgets'] = widgets
	import zim
	zim.gui = gui
