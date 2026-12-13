#!/usr/bin/env python3
'''Real-GTK integration test for HoverEdit.

Tested on Zim 0.77.2 and GTK 3.24 on Linux X11. For instructions see
tests/gui/README.md. It never touches your real notebooks or Zim
configuration: it works on a temporary copy of the example notebook
with temporary XDG folders.

Linux headless:
	ZIM_SOURCE=~/src/zim-desktop-wiki xvfb-run -a -s "-screen 0 1600x1000x24" \
		python3 tests/gui/gui_integration.py --report /tmp/hoveredit-gui.json

Windows (MSYS2 MinGW64 shell with GTK3 + PyGObject, Zim source checkout):
	ZIM_SOURCE=/c/src/zim-desktop-wiki python3 tests/gui/gui_integration.py

Exit code 0 when all checks pass.
'''

import os
import gc
import sys
import json
import time
import shutil
import argparse
import tempfile
import platform
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))

# ----------------------------------------------------------------------
# Isolated environment - must happen before importing zim

TMP = tempfile.mkdtemp(prefix='hoveredit-gui-')
for var in ('XDG_DATA_HOME', 'XDG_CONFIG_HOME', 'XDG_CACHE_HOME'):
	os.environ[var] = os.path.join(TMP, var.lower())
	os.makedirs(os.environ[var], exist_ok=True)
PLUGIN_DST = os.path.join(os.environ['XDG_DATA_HOME'], 'zim', 'plugins', 'hoveredit')
shutil.copytree(os.path.join(ROOT, 'hoveredit'), PLUGIN_DST, ignore=shutil.ignore_patterns('__pycache__'))
NB_DIR = os.path.join(TMP, 'HoverEditTestNotebook')
shutil.copytree(os.path.join(ROOT, 'test-notebook', 'HoverEditTestNotebook'), NB_DIR)

if os.environ.get('ZIM_SOURCE'):
	src = os.path.abspath(os.environ['ZIM_SOURCE'])
	sys.path.insert(0, src)
	sys.argv[0] = os.path.join(src, 'zim.py')

import gi # noqa: E402
gi.require_version('Gtk', '3.0')
gi.require_version('Gdk', '3.0')
from gi.repository import Gtk, Gdk # noqa: E402

import zim # noqa: E402
import zim.gui.widgets # noqa: E402
from zim.newfs import LocalFolder # noqa: E402
from zim.notebook import Notebook, Path # noqa: E402
from zim.plugins import PluginManager, find_extension # noqa: E402
from zim.gui.mainwindow import MainWindow # noqa: E402


RESULTS = []
DIALOGS = []


def dialog_cb(dialog):
	'''Zim's dialog test hook: record and cancel every dialog'''
	DIALOGS.append(dialog.__class__.__name__)
	try:
		dialog.destroy()
	except Exception:
		pass


zim.gui.widgets.TEST_MODE = True
zim.gui.widgets.TEST_MODE_RUN_CB = dialog_cb


def process(ms):
	end = time.monotonic() + ms / 1000.0
	while time.monotonic() < end:
		while Gtk.events_pending():
			Gtk.main_iteration_do(False)
		time.sleep(0.003)
	while Gtk.events_pending():
		Gtk.main_iteration_do(False)


def check(name, spec_case=None):
	def deco(func):
		def run(ctx):
			t0 = time.monotonic()
			try:
				detail = func(ctx) or ''
				RESULTS.append({'name': name, 'case': spec_case, 'status': 'PASS', 'detail': str(detail),
					'seconds': round(time.monotonic() - t0, 3)})
			except Exception as err:
				RESULTS.append({'name': name, 'case': spec_case, 'status': 'FAIL',
					'detail': '%s: %s' % (type(err).__name__, err), 'trace': traceback.format_exc()})
			finally:
				ctx.reset()
		run.__name__ = func.__name__
		return run
	return deco


def snapshot(folder):
	out = {}
	for dirpath, dirnames, filenames in os.walk(folder):
		dirnames[:] = [d for d in dirnames if d != '.zim']
		for fn in filenames:
			p = os.path.join(dirpath, fn)
			with open(p, 'rb') as fh:
				out[os.path.relpath(p, folder)] = (fh.read(), os.stat(p).st_mtime_ns)
	return out


def page_file(name):
	return os.path.join(NB_DIR, *[p.replace(' ', '_') for p in name.split(':')]) + '.txt'


def read(name):
	with open(page_file(name), encoding='utf-8') as fh:
		return fh.read()


def rss_kb():
	try:
		with open('/proc/self/statm') as fh:
			return int(fh.read().split()[1]) * os.sysconf('SC_PAGE_SIZE') // 1024
	except Exception:
		return None


class Context(object):

	def __init__(self):
		self.nb = Notebook.new_from_dir(LocalFolder(NB_DIR))
		self.nb.index.check_and_update()
		self.window = MainWindow(self.nb, page=Path('Home'))
		self.window.init_uistate()
		self.window.set_default_size(1400, 900)
		# Bypass the Zim TEST_MODE dialog hook for the main window.
		Gtk.Window.show_all(self.window)
		Gtk.Window.present(self.window)
		process(500)
		self.plugin = PluginManager.load_plugin('hoveredit')
		self.mod = sys.modules['zim.plugins.hoveredit']
		self.refresh()
		self.timings = []
		orig_show = self.session.show

		def timed_show(href):
			t0 = time.perf_counter()
			r = orig_show(href)
			process(0) # let GTK lay out and draw
			self.timings.append((href, (time.perf_counter() - t0) * 1000))
			return r

		self.session.show = timed_show
		self.prefs = self.plugin.preferences

	def refresh(self):
		ext = find_extension(self.window.pageview, self.mod.HoverEditPageViewExtension)
		self.session = ext.session

	@property
	def host(self):
		return self.window.pageview

	@property
	def popup(self):
		return self.session.popup

	@property
	def preview(self):
		return self.session.editor.pageview

	def reset(self):
		try:
			if self.session.popup is not None and self.session.popup.is_visible():
				self.session.controller.request_close()
		except Exception:
			pass
		for k, v in self.mod.prefs.DEFAULTS.items():
			self.prefs[k] = v
		process(50)

	def hover(self, href, wait=None):
		self.host.textview.emit('link-enter', {'href': href})
		if wait is None:
			wait = self.prefs['hover_delay_ms'] + 250
		process(wait)

	def leave(self):
		self.host.textview.emit('link-leave', {'href': ''})

	def visible(self):
		return self.popup is not None and self.popup.is_visible()

	def key(self, keyval, mods=0, widget=None):
		widget = widget or self.window.get_focus() or self.window
		# Route the event through the host window where Zim dispatches
		# shortcuts. Gtk.test_widget_send_key can miss popover children.
		assert self.window.get_focus() is widget
		event = Gdk.Event.new(Gdk.EventType.KEY_PRESS)
		event.window = self.window.get_window()
		event.keyval = keyval
		event.state = Gdk.ModifierType(mods)
		event.set_device(self.window.get_display().get_default_seat().get_keyboard())
		ok = self.window.emit('key-press-event', event)
		process(80)
		return ok

	def click_into_preview(self):
		self.session.controller.popup_activated()
		self.preview.textview.grab_focus()
		process(80)


# ----------------------------------------------------------------------
# Checks

@check('preview appears after the delay, not before, without taking focus', 'hover activation')
def t_hover(ctx):
	ctx.prefs['dismiss_delay_ms'] = 10000
	focus = ctx.window.get_focus()
	ctx.hover('Research:Fano Noise', wait=200)
	assert not ctx.visible(), 'visible before delay'
	process(450)
	assert ctx.visible(), 'not visible after delay'
	assert ctx.window.get_focus() is focus, 'focus moved'
	assert ctx.session.editor.page.name == 'Research:Fano Noise'
	return 'show() took %.1f ms' % ctx.timings[-1][1]


@check('leaving the link before the delay cancels', 2)
def t_leave_early(ctx):
	ctx.hover('Research', wait=150)
	ctx.leave()
	process(800)
	assert not ctx.visible()


@check('rapid movement across links shows nothing', 1)
def t_rapid(ctx):
	for i in range(40):
		ctx.hover(['Research', 'Circular:Alpha', 'Formatting'][i % 3], wait=20)
		ctx.leave()
	process(800)
	assert not ctx.visible()


@check('pointer may travel from link to popup; unedited popup closes after grace period', 3)
def t_grace(ctx):
	ctx.hover('Research')
	assert ctx.visible()
	ctx.leave()
	ctx.session.controller.popup_enter() # pointer reached the popup
	process(1500)
	assert ctx.visible(), 'closed while pointer in popup'
	orig = ctx.session.pointer_in_popup
	ctx.session.pointer_in_popup = lambda: False
	try:
		ctx.session.controller.popup_leave()
		process(300)
		assert ctx.visible(), 'closed before grace period'
		process(400)
		assert not ctx.visible(), 'not closed after grace period'
	finally:
		ctx.session.pointer_in_popup = orig


@check('edit in popup, Escape saves to the linked page, reopen shows edit', 4)
def t_edit(ctx):
	ctx.prefs['dismiss_delay_ms'] = 10000
	ctx.hover('Research:Fano Noise')
	ctx.click_into_preview()
	assert ctx.session.controller.state == 'EDITING'
	buf = ctx.preview.textview.get_buffer()
	buf.place_cursor(buf.get_end_iter())
	buf.insert_at_cursor('\nGUI test edit ✓')
	assert ctx.session.editor.page.modified
	ctx.key(Gdk.KEY_Escape, widget=ctx.preview.textview)
	assert not ctx.visible(), 'Escape did not close'
	assert 'GUI test edit ✓' in read('Research:Fano Noise'), 'not saved'
	assert ctx.window.get_focus() is ctx.host.textview, 'focus not returned to host'
	ctx.hover('Research:Fano Noise')
	start, end = ctx.preview.textview.get_buffer().get_bounds()
	assert 'GUI test edit' in start.get_text(end)


@check('undo / redo shortcuts act on the popup page only', 17)
def t_undo(ctx):
	ctx.prefs['dismiss_delay_ms'] = 10000
	host_text = ctx.host.textview.get_buffer().get_text(*ctx.host.textview.get_buffer().get_bounds(), True)
	ctx.hover('Circular:Alpha')
	ctx.click_into_preview()
	buf = ctx.preview.textview.get_buffer()
	before = buf.get_text(*buf.get_bounds(), True)
	buf.place_cursor(buf.get_end_iter())
	with buf.user_action:
		buf.insert_at_cursor('typed text')
	ctx.key(Gdk.KEY_z, Gdk.ModifierType.CONTROL_MASK, widget=ctx.preview.textview)
	after = buf.get_text(*buf.get_bounds(), True)
	assert after == before, 'undo did not restore text: %r' % after[-40:]
	ctx.key(Gdk.KEY_z, Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.SHIFT_MASK, widget=ctx.preview.textview)
	assert 'typed text' in buf.get_text(*buf.get_bounds(), True), 'redo failed'
	host_after = ctx.host.textview.get_buffer().get_text(*ctx.host.textview.get_buffer().get_bounds(), True)
	assert host_after == host_text, 'host page changed'


@check('formatting and embedded objects survive an edit', 16)
def t_formatting(ctx):
	from zim.formats import get_format
	wiki = get_format('wiki')
	ctx.prefs['dismiss_delay_ms'] = 10000
	original = read('Formatting').split('\n\n', 1)[1]
	ctx.hover('Formatting')
	ctx.click_into_preview()
	buf = ctx.preview.textview.get_buffer()
	buf.place_cursor(buf.get_end_iter())
	buf.insert_at_cursor('\nappended line')
	ctx.key(Gdk.KEY_Escape, widget=ctx.preview.textview)
	saved = read('Formatting').split('\n\n', 1)[1]
	expected = wiki.Parser().parse(original.rstrip('\n') + '\n\nappended line\n')
	got = wiki.Parser().parse(saved)
	for tag in ('h', 'strong', 'emphasis', 'mark', 'strike', 'code', 'pre', 'li', 'img', 'table', 'link', 'line'):
		n_exp = len(list(expected._etree.iter(tag)))
		n_got = len(list(got._etree.iter(tag)))
		assert n_exp == n_got, '%s: expected %i got %i' % (tag, n_exp, n_got)
	assert 'appended line' in saved


@check('self-reference: shared read-only preview, host cursor/selection preserved', 8)
def t_self(ctx):
	ctx.prefs['dismiss_delay_ms'] = 10000
	buf = ctx.host.textview.get_buffer()
	buf.select_range(buf.get_iter_at_offset(20), buf.get_iter_at_offset(30))
	before = snapshot(NB_DIR)
	ctx.hover('#external')
	assert ctx.visible()
	assert ctx.session.editor.mode == 'shared'
	assert not ctx.preview.textview.get_editable()
	sel = [i.get_offset() for i in buf.get_selection_bounds()]
	assert sel == [20, 30], 'selection moved to %r' % sel
	ctx.session.controller.request_close()
	sel = [i.get_offset() for i in buf.get_selection_bounds()]
	assert sel == [20, 30], 'selection not restored: %r' % sel
	assert before == snapshot(NB_DIR)


@check('missing page: editable template, no write on hover', 9)
def t_missing(ctx):
	before = snapshot(NB_DIR)
	ctx.hover('Research:Dark Current')
	assert ctx.visible() and not ctx.popup.placeholder.get_visible()
	assert ctx.session._draft and ctx.preview.textview.get_editable()
	assert ctx.preview.textview.get_buffer().showing_template
	assert not ctx.session.editor.page.modified
	assert ctx.popup.insert_button.get_visible()
	ctx.session.controller.request_close()
	assert before == snapshot(NB_DIR)


@check('hovering every link without editing changes no file', 'no-op previews')
def t_noop(ctx):
	before = snapshot(NB_DIR)
	links = set()
	buf = ctx.host.textview.get_buffer()
	it = buf.get_start_iter()
	while not it.is_end():
		link = buf.get_link_data(it)
		if link:
			links.add(link['href'])
		it.forward_char()
	for href in sorted(links):
		ctx.hover(href)
		ctx.session.controller.request_close()
		process(30)
	assert before == snapshot(NB_DIR), 'files changed'
	return '%i links hovered' % len(links)


@check('simulated save failure keeps popup and content; retry works', 14)
def t_save_failure(ctx):
	ctx.prefs['dismiss_delay_ms'] = 10000
	ctx.hover('Circular:Beta')
	ctx.click_into_preview()
	buf = ctx.preview.textview.get_buffer()
	buf.place_cursor(buf.get_end_iter())
	buf.insert_at_cursor('\nkeep me')
	page = ctx.session.editor.page
	orig = page.source_file.writelines_with_etag

	def fail(*a, **kw):
		raise OSError('simulated disk full')

	page.source_file.writelines_with_etag = fail
	n = len(DIALOGS)
	ctx.session.controller.request_close()
	assert ctx.visible(), 'popup closed although save failed'
	assert page.modified
	assert len(DIALOGS) > n, 'no Zim error dialog'
	page.source_file.writelines_with_etag = orig
	assert ctx.session.controller.request_close()
	assert 'keep me' in read('Circular:Beta')


@check('cancelled save during Ctrl+R retains unsaved text for retry', 'reload safety')
def t_reload_failed(ctx):
	ctx.prefs['dismiss_delay_ms'] = 10000
	name = 'Circular:Alpha'
	ctx.hover(name)
	ctx.click_into_preview()
	buf = ctx.preview.textview.get_buffer()
	buf.place_cursor(buf.get_end_iter())
	buf.insert_at_cursor('\nretain after cancelled save')
	page = ctx.session.editor.page
	original = page.source_file.writelines_with_etag
	before = read(name)
	count = len(DIALOGS)

	def fail(*a, **kw):
		raise OSError('simulated reload write failure')

	try:
		page.source_file.writelines_with_etag = fail
		ctx.key(Gdk.KEY_r, Gdk.ModifierType.CONTROL_MASK, widget=ctx.preview.textview)
		assert 'SavePageErrorDialog' in DIALOGS[count:], 'save was not attempted'
		assert ctx.visible() and page.modified
		assert 'retain after cancelled save' in buf.get_text(*buf.get_bounds(), True)
		assert read(name) == before
		assert 'NOT SAVED' in ctx.popup.status.get_text()
	finally:
		page.source_file.writelines_with_etag = original
	assert ctx.session.controller.request_close()
	assert 'retain after cancelled save' in read(name)


@check('editing disabled shows read-only status and preserves file', 'read-only')
def t_readonly(ctx):
	before = snapshot(NB_DIR)
	ctx.prefs['enable_editing'] = False
	ctx.hover('Research')
	ctx.click_into_preview()
	assert not ctx.preview.textview.get_editable()
	assert 'Read-only' in ctx.popup.status.get_text()
	ctx.key(Gdk.KEY_Escape, widget=ctx.preview.textview)
	assert not ctx.visible()
	assert before == snapshot(NB_DIR)


@check('link click navigation still works with the plugin', 18)
def t_navigation(ctx):
	ctx.host.textview.emit('link-clicked', {'href': 'Research'})
	process(200)
	assert ctx.window.page.name == 'Research', ctx.window.page.name
	ctx.window.open_page(Path('Home'))
	process(200)


@check('rename target while editing: edit saved and moved', 13)
def t_rename(ctx):
	ctx.prefs['dismiss_delay_ms'] = 10000
	ctx.hover('Research:Image Sensors:Readout Chain')
	ctx.click_into_preview()
	buf = ctx.preview.textview.get_buffer()
	buf.place_cursor(buf.get_end_iter())
	buf.insert_at_cursor('\nbefore rename')
	ctx.nb.move_page(Path('Research:Image Sensors:Readout Chain'), Path('Research:Readout Chain'))
	process(200)
	assert not ctx.visible()
	assert 'before rename' in read('Research:Readout Chain')


@check('repeated open/close: memory and object counts', 15)
def t_repeat(ctx):
	ctx.prefs['dismiss_delay_ms'] = 10000
	ctx.prefs['hover_delay_ms'] = 50
	pages = ['Research', 'Circular:Alpha', 'Research:Fano Noise', 'Formatting', 'Unicode Ünïcødé']
	from zim.gui.pageview import PageView
	from zim.gui.pageview.textbuffer import TextBuffer

	def count(klass):
		return sum(1 for o in gc.get_objects() if isinstance(o, klass))

	for i in range(20):
		ctx.hover(pages[i % 5], wait=120)
		ctx.session.controller.request_close()
	gc.collect()
	rss0, pv0, tb0 = rss_kb(), count(PageView), count(TextBuffer)
	for i in range(200):
		ctx.hover(pages[i % 5], wait=120)
		ctx.session.controller.request_close()
	gc.collect()
	process(200)
	rss1, pv1, tb1 = rss_kb(), count(PageView), count(TextBuffer)
	assert pv1 == pv0, 'PageView count %i -> %i' % (pv0, pv1)
	assert tb1 <= tb0 + 2, 'TextBuffer count %i -> %i' % (tb0, tb1)
	return 'RSS %s kB -> %s kB over 200 cycles; PageViews %i; TextBuffers %i -> %i' % (rss0, rss1, pv1, tb0, tb1)


@check('small page latency after the hover delay (target 150 ms)', 'performance')
def t_latency(ctx):
	vals = []
	for i in range(10):
		ctx.hover('Research:Fano Noise' if i % 2 else 'Circular:Alpha')
		vals.append(ctx.timings[-1][1])
		ctx.session.controller.request_close()
	vals.sort()
	return 'median %.1f ms, max %.1f ms' % (vals[len(vals) // 2], vals[-1])


@check('disabling the plugin while editing saves', 12)
def t_disable(ctx):
	ctx.prefs['dismiss_delay_ms'] = 10000
	ctx.hover('Research')
	ctx.click_into_preview()
	buf = ctx.preview.textview.get_buffer()
	buf.place_cursor(buf.get_end_iter())
	buf.insert_at_cursor('\nsaved on disable')
	PluginManager.remove_plugin('hoveredit')
	process(100)
	assert 'saved on disable' in read('Research')
	PluginManager.load_plugin('hoveredit')
	process(100)
	ctx.refresh()


@check('closing the main window while editing saves', 11)
def t_close(ctx):
	ctx.prefs['dismiss_delay_ms'] = 10000
	ctx.hover('Circular:Alpha')
	ctx.click_into_preview()
	buf = ctx.preview.textview.get_buffer()
	buf.place_cursor(buf.get_end_iter())
	buf.insert_at_cursor('\nsaved at close')
	ctx.window.close()
	process(300)
	assert 'saved at close' in read('Circular:Alpha')


def nested(ctx, *links):
	ctx.prefs['hover_delay_ms'] = 60
	ctx.prefs['dismiss_delay_ms'] = 10000
	node = ctx.session
	for name in links:
		node.host.textview.emit('link-enter', {'href': name})
		process(220)
		assert node.is_visible(), name
		last = node
		node = node.child
	return last


def edit_node(node, word):
	tv = node.editor.pageview.textview
	tv.grab_focus()
	process(60)
	buf = tv.get_buffer()
	buf.place_cursor(buf.get_end_iter())
	buf.insert_at_cursor('\n' + word)
	assert node.editor.page.modified


@check('cycle back to parent offers a return action without another buffer', 'cycle')
def t_cycle(ctx):
	before = snapshot(NB_DIR)
	node = nested(ctx, 'Circular:Alpha','Beta','Alpha')
	assert node._cycle is ctx.session and node.editor.page is None
	assert node.popup.placeholder.get_visible()
	node.popup.placeholder_button.clicked()
	process(120)
	assert ctx.session.deepest() is ctx.session and ctx.visible()
	assert ctx.window.get_focus() is ctx.preview.textview
	assert before == snapshot(NB_DIR)


@check('cycle back to Home keeps the original cursor and file', 'home')
def t_cycle_home(ctx):
	pos = ctx.host.get_cursor_pos()
	node = nested(ctx, 'Research','Home')
	assert node._cycle is ctx.host and node.editor.page is None
	node.popup.placeholder_button.clicked()
	process(100)
	assert not ctx.visible()
	assert ctx.host.get_cursor_pos() == pos


@check('depth limit from preferences and reducing depth while editing', 'depth')
def t_depth(ctx):
	ctx.prefs['max_depth'] = 2
	node = nested(ctx,'Research','+Image Sensors')
	node.editor.pageview.textview.emit('link-enter', {'href':'Fano Noise'})
	process(250)
	assert ctx.session.deepest() is node
	edit_node(node, 'depth change saved')
	ctx.prefs['max_depth'] = 1
	process(100)
	assert not node.is_visible() and ctx.visible()
	assert 'depth change saved' in read('Research:Image Sensors')


@check('pending child timer cancelled on parent close and reuse', 'cancel')
def t_pending(ctx):
	root = nested(ctx, 'Research')
	ctx.prefs['hover_delay_ms'] = 350
	root.editor.pageview.textview.emit('link-enter', {'href':'+Fano Noise'})
	assert root.child.controller.pending is not None
	assert root.controller.request_close()
	process(510)
	assert not root.child.is_visible() and not root.is_visible()
	assert root.child.controller.pending is None


@check('nested pin keeps the branch open until explicit close', 'pin')
def t_pin(ctx):
	node = nested(ctx,'Research','+Fano Noise')
	node.popup.pin_button.clicked()
	assert node.pinned and ctx.session.branch_pinned()
	ctx.prefs['dismiss_delay_ms'] = 100
	node.editor.pageview.textview.grab_focus()
	ctx.host.textview.grab_focus()
	node.popup_leave()
	ctx.session.popup_leave()
	process(420)
	assert node.is_visible() and ctx.visible()
	ctx.key(Gdk.KEY_Escape, Gdk.ModifierType.SHIFT_MASK, widget=ctx.host.textview)
	assert not ctx.visible() and not node.is_visible() and not node.pinned


@check('failed child write blocks chain dismissal and preserves both edits for retry', 'nested failure')
def t_failed_branch(ctx):
	parent = nested(ctx,'Research')
	edit_node(parent,'parent retained')
	parent.editor.pageview.textview.emit('link-enter', {'href':'+Fano Noise'})
	process(300)
	node = parent.child
	edit_node(node,'child retained')
	page = node.editor.page
	orig = page.source_file.writelines_with_etag
	def fail(*a, **kw):
		raise OSError('simulated child write failure')
	try:
		page.source_file.writelines_with_etag = fail
		ctx.key(Gdk.KEY_Escape, Gdk.ModifierType.SHIFT_MASK, widget=node.editor.pageview.textview)
		assert node.is_visible() and parent.is_visible() and page.modified
		assert 'NOT SAVED' in node.popup.status.get_text()
		for level, phrase in ((node,'child retained'),(parent,'parent retained')):
			buf = level.editor.pageview.textview.get_buffer()
			assert phrase in buf.get_text(*buf.get_bounds(), True)
	finally:
		page.source_file.writelines_with_etag = orig
	assert parent.controller.request_close()
	assert 'parent retained' in read('Research')
	assert 'child retained' in read('Research:Fano Noise')


@check('read-only preference applies to every preview', 'nested read-only')
def t_nested_ro(ctx):
	ctx.prefs['enable_editing'] = False
	nested(ctx,'Research','+Image Sensors','Fano Noise')
	assert len(list(ctx.session.visible_levels())) == 3
	for node in ctx.session.visible_levels():
		assert not node.editor.pageview.textview.get_editable()


@check('changing popup dimensions updates settings for future popups', 'size')
def t_size(ctx):
	node = nested(ctx,'Research')
	node.remember_size(480, 320)
	assert node.controller.request_close()
	node = nested(ctx,'Research')
	assert tuple(node.popup.vbox.get_size_request()) == (480,320)


@check('disabling with two edited pages saves both and releases the chain', 'nested disable')
def t_nested_disable(ctx):
	parent = nested(ctx,'Research')
	edit_node(parent,'nested disable parent')
	parent.editor.pageview.textview.emit('link-enter', {'href':'+Fano Noise'})
	process(300)
	node = parent.child
	edit_node(node,'nested disable child')
	PluginManager.remove_plugin('hoveredit')
	process(150)
	assert 'nested disable parent' in read('Research')
	assert 'nested disable child' in read('Research:Fano Noise')
	assert not parent.is_visible() and not node.is_visible()
	PluginManager.load_plugin('hoveredit')
	ctx.refresh()


NESTED_CHECKS = [t_cycle,t_cycle_home,t_depth,t_pending,t_pin,t_failed_branch,t_nested_ro,t_size,t_nested_disable]

CHECKS = [t_hover, t_leave_early, t_rapid, t_grace, t_edit, t_undo, t_formatting, t_self,
	t_missing, t_noop, t_save_failure, t_reload_failed, t_readonly, t_navigation, t_rename, t_repeat, t_latency,
	t_disable] + NESTED_CHECKS + [t_close]


def main():
	parser = argparse.ArgumentParser()
	parser.add_argument('--report', help='write JSON report to this file')
	args = parser.parse_args()
	ctx = Context()
	for c in CHECKS:
		c(ctx)
		process(50)
	env = {
		'python': platform.python_version(), 'platform': platform.platform(),
		'gtk': '%i.%i.%i' % (Gtk.get_major_version(), Gtk.get_minor_version(), Gtk.get_micro_version()),
		'zim': zim.__version__, 'display': os.environ.get('DISPLAY') or os.environ.get('WAYLAND_DISPLAY'),
		'gdk_backend': type(Gdk.Display.get_default()).__name__,
	}
	print('HoverEdit GUI integration - %(zim)s / GTK %(gtk)s / Python %(python)s / %(gdk_backend)s' % env)
	failed = 0
	for r in RESULTS:
		print('[%s] case %-16s %s  %s' % (r['status'], r['case'], r['name'], r['detail']))
		if r['status'] != 'PASS':
			failed += 1
			print(r.get('trace', ''))
	print('%i checks, %i failed' % (len(RESULTS), failed))
	if args.report:
		with open(args.report, 'w', encoding='utf-8') as fh:
			json.dump({'env': env, 'results': RESULTS, 'dialogs': DIALOGS}, fh, indent=2, ensure_ascii=False)
	shutil.rmtree(TMP, ignore_errors=True)
	return 1 if failed else 0


if __name__ == '__main__':
	sys.exit(main())
