'''Headless end-to-end simulation of the plugin glue.

REAL:  Zim notebook/index/storage, Page objects and their caching, Zim's
       plugin discovery from the user plugin folder (the plugin is copied
       to $XDG_DATA_HOME/zim/plugins/hoveredit), PluginManager
       load/remove, ExtensionBase lifecycle, zim.signals, preferences.
FAKE:  GTK widgets (tests/sim/fakegi.py) and Zim's PageView/TextBuffer
       (tests/sim/fakezim.py), modelled on Zim 0.77.2 source.

This verifies the plugin's own logic and data flow end to end. It does
NOT verify GTK rendering, real event delivery, focus handling by the
window system, or Zim's real TextBuffer. Run this module in its own
process (run_tests.py does that): it installs fake GTK modules.
'''

import os
import gc
import sys
import shutil
import unittest
import tracemalloc

import _env

sys.path.insert(0, os.path.join(_env.HERE, 'sim'))
import fakegi # noqa: E402

_env.isolate_xdg()
PLUGIN_TARGET = os.path.join(os.environ['XDG_DATA_HOME'], 'zim', 'plugins', 'hoveredit')
if not os.path.exists(PLUGIN_TARGET):
	shutil.copytree(_env.PLUGIN_DIR, PLUGIN_TARGET, ignore=shutil.ignore_patterns('__pycache__'))

ZIM = _env.setup_zim(gtk_installer=fakegi.install)

if ZIM is not None:
	import fakezim
	fakezim.install()
	from zim.plugins import PluginManager, find_extension
	from zim.notebook import Path

SIM = fakegi.SIM
Event = fakegi.Event
kv = fakegi.keyval_from_name
CTRL = fakegi.ModifierType.CONTROL_MASK
SHIFT = fakegi.ModifierType.SHIFT_MASK


class FakeClock(object):

	def __init__(self):
		self.now = 0
		self._timers = {}
		self._next = 1

	def timeout_add(self, ms, cb):
		sid = self._next
		self._next += 1
		self._timers[sid] = (self.now + ms, cb)
		return sid

	def source_remove(self, sid):
		self._timers.pop(sid, None)

	def advance(self, ms):
		end = self.now + ms
		while True:
			due = [(t, s) for s, (t, cb) in self._timers.items() if t <= end]
			if not due:
				break
			t, sid = min(due)
			self.now = t
			_, cb = self._timers.pop(sid)
			cb()
		self.now = end

	@property
	def pending(self):
		return len(self._timers)


@unittest.skipIf(ZIM is None, 'Zim not importable or GTK stand-in already installed')
class SimBase(unittest.TestCase):

	def setUp(self):
		SIM.reset()
		self.folder = _env.copy_test_notebook()
		self.nb = _env.open_notebook(self.folder)
		self.assertIn('hoveredit', PluginManager.list_installed_plugins())
		self.plugin = PluginManager.load_plugin('hoveredit')
		self.mod = sys.modules['zim.plugins.hoveredit']
		self.assertEqual(self.mod.__file__, os.path.join(PLUGIN_TARGET, '__init__.py'))
		self.win = self.open_window('Home')
		self.session = self.session_for(self.win)
		self.clock = FakeClock()
		self.session.controller.scheduler = self.clock

	def tearDown(self):
		PluginManager.remove_plugin('hoveredit')
		for key in list(self.plugin.preferences.keys()):
			self.plugin.preferences[key] = self.mod.prefs.DEFAULTS[key]

	def open_window(self, page):
		return fakezim.MainWindow(self.nb, page)

	def session_for(self, win):
		ext = find_extension(win.pageview, self.mod.HoverEditPageViewExtension)
		return ext.session

	# -- helpers

	@property
	def host(self):
		return self.win.pageview

	@property
	def popup(self):
		return self.session.popup

	@property
	def preview(self):
		return self.session.editor.pageview

	def file_text(self, name):
		parts = [p.replace(' ', '_') for p in name.split(':')]
		with open(os.path.join(self.folder, *parts) + '.txt', encoding='utf-8') as fh:
			return fh.read()

	def hover(self, href, ms=400, state=0, win=None, session=None):
		win = win or self.win
		tv = win.pageview.textview
		SIM.current_event = Event(state=state)
		SIM.pointer_widget = tv
		tv.hover_link = {'href': href}
		tv.emit('link-enter', {'href': href})
		(session or self.session).controller.scheduler.advance(ms) if ms else None

	def leave_link(self, win=None):
		win = win or self.win
		tv = win.pageview.textview
		tv.hover_link = None
		tv.emit('link-leave', {'href': 'x'})

	def pointer_to_popup(self):
		SIM.pointer_widget = self.popup.popover
		self.win.pageview.textview.hover_link = None
		self.popup.popover.emit('enter-notify-event', Event())

	def click_into_preview(self):
		self.pointer_to_popup()
		self.popup.popover.emit('button-press-event', Event())
		self.preview.textview.grab_focus()

	def key(self, name, state=0):
		return self.win.dispatch_key(Event(keyval=kv(name), state=state))


class TestDiscoveryAndHover(SimBase):

	def test_plugin_metadata_and_preferences(self):
		info = self.plugin.plugin_info
		self.assertEqual(info['name'], 'HoverEdit')
		self.assertIn('0.9.5', info['description'])
		self.assertEqual(self.plugin.preferences['hover_delay_ms'], 400)
		self.assertEqual(self.plugin.extension_classes, [self.mod.HoverEditPageViewExtension])

	def test_hover_opens_native_editor_without_focus(self):
		focus_before = self.win.get_focus()
		self.hover('Research:Fano Noise')
		self.assertTrue(self.popup.is_visible())
		self.assertFalse(self.popup.popover.modal)
		self.assertIs(self.win.get_focus(), focus_before) # no focus stealing
		self.assertEqual(self.session.editor.page.name, 'Research:Fano Noise')
		self.assertIn('Research:Fano Noise', self.popup.title.markup)
		self.assertEqual(self.session.editor.mode, 'edit')
		self.assertTrue(self.preview.textview.editable)
		self.assertEqual(self.session.controller.state, 'PREVIEW')
		# the preview's PageView is not extendable -> no recursive previews
		self.assertFalse(self.preview._zim_extendable_registered)
		self.assertEqual(self.preview.__zim_extension_objects__, [])

	def test_external_links_ignored(self):
		for href in ('https://zim-wiki.org', 'mailto:a@b.org', 'file:///tmp/x', './notes.pdf', 'wp?Fano'):
			self.hover(href, ms=1000)
		self.assertIsNone(self.popup)
		self.assertEqual(self.clock.pending, 0)

	def test_case1_rapid_movement(self):
		for i in range(30):
			self.hover('Research', ms=50)
			self.leave_link()
			self.hover('Circular:Alpha', ms=50)
			self.leave_link()
		self.assertIsNone(self.popup)
		self.assertEqual(self.clock.pending, 0)

	def test_no_preview_while_selecting(self):
		self.hover('Research', ms=1000, state=fakegi.ModifierType.BUTTON1_MASK)
		self.assertIsNone(self.popup)
		self.host.textview.emit('button-press-event', Event())
		self.hover('Research', ms=1000)
		self.assertIsNone(self.popup) # button still held
		self.host.textview.emit('button-release-event', Event())
		self.leave_link()
		self.hover('Research', ms=400)
		self.assertTrue(self.popup.is_visible())

	def test_require_ctrl_preference(self):
		self.plugin.preferences['require_ctrl'] = True
		self.hover('Research', ms=1000)
		self.assertIsNone(self.popup)
		self.host.textview.emit('key-press-event', Event(keyval=kv('Control_L')))
		self.clock.advance(400)
		self.assertTrue(self.popup.is_visible())

	def test_case3_link_to_popup_and_dismiss(self):
		self.hover('Research')
		self.leave_link()
		self.clock.advance(200)
		self.pointer_to_popup()
		self.clock.advance(3000)
		self.assertTrue(self.popup.is_visible())
		SIM.pointer_widget = self.host.textview
		self.popup.popover.emit('leave-notify-event', Event(detail=fakegi.NotifyType.NONLINEAR))
		self.clock.advance(499)
		self.assertTrue(self.popup.is_visible())
		self.clock.advance(1)
		self.assertFalse(self.popup.is_visible())

	def test_leave_into_child_window_is_not_a_leave(self):
		self.hover('Research')
		self.pointer_to_popup()
		self.popup.popover.emit('leave-notify-event', Event(detail=fakegi.NotifyType.INFERIOR))
		self.clock.advance(5000)
		self.assertTrue(self.popup.is_visible())

	def test_typing_in_host_dismisses_preview(self):
		self.hover('Research')
		self.host.textview.emit('key-press-event', Event(keyval=kv('a')))
		self.assertFalse(self.popup.is_visible())

	def test_escape_in_host_closes_preview(self):
		self.hover('Research')
		self.assertEqual(self.key('Escape'), 'focus-widget') # host textview handled it
		self.assertFalse(self.popup.is_visible())

	def test_case18_link_click_not_blocked(self):
		self.hover('Research')
		r = self.host.textview.emit('button-press-event', Event())
		self.assertFalse(r) # event continues to Zim's link handling
		self.assertFalse(self.popup.is_visible())


class TestEditingAndSaving(SimBase):

	def test_case4_edit_save_reopen(self):
		self.hover('Research:Fano Noise')
		self.click_into_preview()
		self.assertEqual(self.session.controller.state, 'EDITING')
		self.preview.textview.get_buffer().user_append('Edited in HoverEdit ✓\n')
		page = self.session.editor.page
		self.assertTrue(page.modified)
		SIM.pointer_widget = None
		self.clock.advance(60000) # moving away never closes an editor
		self.assertTrue(self.popup.is_visible())
		self.assertEqual(self.key('Escape'), 'window-handler')
		self.assertFalse(self.popup.is_visible())
		self.assertFalse(page.modified)
		self.assertIn('Edited in HoverEdit ✓', self.file_text('Research:Fano Noise'))
		self.assertIs(self.win.get_focus(), self.host.textview) # focus returned
		# reopen shows the saved content (same cached Page/buffer)
		self.hover('Research:Fano Noise')
		self.assertIn('Edited in HoverEdit', self.preview.textview.get_buffer().text())

	def test_case5_saved_content_survives_restart(self):
		self.hover('Circular:Alpha')
		self.click_into_preview()
		self.preview.textview.get_buffer().user_append('persisted line\n')
		self.session.controller.request_close()
		PluginManager.remove_plugin('hoveredit')
		del self.win, self.session
		self.nb = None
		gc.collect()
		nb2 = _env.open_notebook(self.folder)
		self.assertIn('persisted line', ''.join(nb2.get_page(Path('Circular:Alpha')).dump('wiki')))
		self.plugin = PluginManager.load_plugin('hoveredit')

	def test_case6_page_open_in_another_window_is_shared_readonly(self):
		other = self.open_window('Research:Fano Noise')
		obuf = other.pageview.textview.get_buffer()
		obuf.select_range(fakezim.Iter(17), fakezim.Iter(30)) # selection in other window
		self.hover('Research:Fano Noise')
		self.assertEqual(self.session.editor.mode, 'shared')
		self.assertIs(self.preview.textview.get_buffer(), obuf) # one shared buffer
		self.assertFalse(self.preview.textview.editable)
		self.assertIn('read-only', self.popup.badge.get_text())
		self.assertEqual((obuf.get_insert().offset, obuf.get_selection_bound().offset), (17, 30))
		self.click_into_preview()
		self.key('Escape')
		self.assertEqual((obuf.get_insert().offset, obuf.get_selection_bound().offset), (17, 30))
		self.assertEqual(obuf.marks, []) # temporary marks removed

	def test_shared_mode_click_does_not_move_cursor(self):
		hbuf = self.host.textview.get_buffer()
		hbuf.select_range(fakezim.Iter(3), fakezim.Iter(8))
		self.hover('Home') # self-reference -> shared
		handled = self.preview.textview.emit('button-press-event', Event())
		self.assertTrue(handled) # default handler (cursor placement) blocked
		self.assertIs(self.win.get_focus(), self.preview.textview)
		self.assertEqual(self.session.controller.state, 'EDITING')
		self.assertEqual((hbuf.get_insert().offset, hbuf.get_selection_bound().offset), (3, 8))

	def test_page_opened_in_new_window_closes_editing_popup(self):
		self.hover('Research')
		self.click_into_preview()
		self.preview.textview.get_buffer().user_append('saved before second window\n')
		self.open_window('Research') # e.g. "Open in New Window"
		self.assertFalse(self.popup.is_visible())
		self.assertIn('saved before second window', self.file_text('Research'))

	def test_click_elsewhere_closes_preview(self):
		self.hover('Research')
		other = fakegi.Widget()
		self.win.add(other)
		other.grab_focus() # e.g. click into the page index
		self.assertFalse(self.popup.is_visible())

	def test_case7_host_has_unsaved_changes(self):
		hbuf = self.host.textview.get_buffer()
		hbuf.user_append('unsaved host text\n')
		self.assertTrue(self.host.page.modified)
		self.hover('Research')
		self.click_into_preview()
		self.preview.textview.get_buffer().user_append('preview text\n')
		self.key('Escape')
		self.assertIn('preview text', self.file_text('Research'))
		self.assertNotIn('unsaved host text', self.file_text('Home')) # we never save the host page
		self.assertTrue(self.host.page.modified) # still owned by the host editor
		self.assertIn('unsaved host text', hbuf.text())

	def test_case8_self_reference(self):
		hbuf = self.host.textview.get_buffer()
		hbuf.select_range(fakezim.Iter(5), fakezim.Iter(9))
		before = _env.snapshot(self.folder)
		self.hover('#external')
		self.assertEqual(self.session.editor.page.name, 'Home')
		self.assertEqual(self.session.editor.mode, 'shared')
		self.assertEqual((hbuf.get_insert().offset, hbuf.get_selection_bound().offset), (5, 9))
		self.key('Escape')
		self.assertEqual((hbuf.get_insert().offset, hbuf.get_selection_bound().offset), (5, 9))
		self.assertEqual(before, _env.snapshot(self.folder))

	def test_case9_missing_page_not_created(self):
		before = _env.snapshot(self.folder)
		self.hover('Research:Dark Current')
		self.assertTrue(self.popup.is_visible())
		self.assertFalse(self.popup.placeholder.get_visible())
		self.assertTrue(self.popup.body.get_visible())
		self.assertTrue(self.session._draft)
		self.assertEqual(self.session.editor.page.name, 'Research:Dark Current')
		self.assertTrue(self.preview.textview.editable)
		self.key('Escape')
		self.assertEqual(before, _env.snapshot(self.folder))

	def test_case10_readonly_page(self):
		page = self.nb.get_page(Path('ReadOnly Test'))
		page._readonly = True # what Zim sets for non-writable files
		self.hover('ReadOnly Test')
		self.assertTrue(self.preview.readonly)
		self.assertFalse(self.preview.textview.editable)
		self.assertEqual(self.popup.badge.get_text(), 'read-only')

	def test_editing_disabled_preference(self):
		self.plugin.preferences['enable_editing'] = False
		self.hover('Research')
		self.assertEqual(self.session.editor.mode, 'readonly')
		self.assertFalse(self.preview.textview.editable)

	def test_host_readonly_mode_is_respected(self):
		self.host.set_readonly(True)
		self.hover('Research')
		self.assertEqual(self.session.editor.mode, 'readonly')

	def test_case14_save_failure_keeps_content(self):
		self.hover('Circular:Beta')
		self.click_into_preview()
		buf = self.preview.textview.get_buffer()
		buf.user_append('must not be lost\n')
		page = self.session.editor.page
		original = page.source_file.writelines_with_etag

		def fail(*a, **kw):
			raise OSError('Simulated: disk full')

		page.source_file.writelines_with_etag = fail
		self.key('Escape')
		self.assertTrue(self.popup.is_visible())
		self.assertEqual(self.session.controller.state, 'EDITING')
		self.assertIn('NOT SAVED', self.popup.status.get_text())
		self.assertTrue(page.modified)
		self.assertEqual(self.preview.save_dialogs, 1)
		page.source_file.writelines_with_etag = original
		self.key('Escape')
		self.assertFalse(self.popup.is_visible())
		self.assertIn('must not be lost', self.file_text('Circular:Beta'))

	def test_case13_rename_target_while_editing(self):
		self.hover('Research:Image Sensors:Readout Chain')
		self.click_into_preview()
		self.preview.textview.get_buffer().user_append('edit before rename\n')
		self.nb.move_page(Path('Research:Image Sensors:Readout Chain'), Path('Research:Readout Chain'))
		self.assertFalse(self.popup.is_visible())
		self.assertIn('edit before rename', self.file_text('Research:Readout Chain'))

	def test_case13_delete_target_while_previewing(self):
		self.hover('Circular:Alpha')
		self.nb.delete_page(Path('Circular:Alpha'))
		self.assertFalse(self.popup.is_visible())

	def test_host_navigation_closes_and_saves(self):
		self.hover('Research')
		self.click_into_preview()
		self.preview.textview.get_buffer().user_append('saved on navigation\n')
		self.win.open_page(Path('Circular:Beta'))
		self.assertFalse(self.popup.is_visible())
		self.assertIn('saved on navigation', self.file_text('Research'))

	def test_open_button_navigates(self):
		self.hover('Research:Fano Noise')
		self.popup.open_button.click()
		self.assertEqual(self.host.page.name, 'Research:Fano Noise')
		self.assertFalse(self.popup.is_visible())

	def test_large_page_is_lazy(self):
		self.hover('Large Page')
		self.assertTrue(self.popup.placeholder.get_visible())
		self.assertIsNone(self.session.editor.page)
		self.popup.placeholder_button.click()
		self.assertEqual(self.session.editor.page.name, 'Large Page')


class TestKeyboard(SimBase):

	def test_case17_shortcuts_go_to_preview_editor(self):
		self.hover('Research')
		self.click_into_preview()
		self.assertEqual(self.key('z', CTRL), 'window-handler')
		self.assertEqual(self.key('Z', CTRL | SHIFT), 'window-handler')
		self.assertEqual(self.key('b', CTRL), 'window-handler')
		self.assertEqual(self.preview.log, ['undo', 'redo', 'bold'])
		self.assertEqual(self.host.log, [])

	def test_host_shortcuts_are_isolated_while_editing(self):
		host_actions = []
		self.win.accelerators[(kv('d'), int(CTRL | SHIFT))] = lambda: host_actions.append('dup line in host')
		self.win.accelerators[(kv('F5'), 0)] = lambda: host_actions.append('F5 on host')
		self.hover('Research')
		self.click_into_preview()
		self.key('d', CTRL | SHIFT)
		self.key('F5')
		self.assertEqual(host_actions, [])
		# after closing, host shortcuts work again
		self.key('Escape')
		self.key('d', CTRL | SHIFT)
		self.assertEqual(host_actions, ['dup line in host'])

	def test_host_shortcuts_unaffected_while_previewing(self):
		self.hover('Research') # popup visible, focus still in host
		self.key('z', CTRL)
		self.assertEqual(self.preview.log, [])

	def test_focus_moving_to_host_closes_editor(self):
		self.hover('Research')
		self.click_into_preview()
		self.preview.textview.get_buffer().user_append('x\n')
		self.host.textview.grab_focus() # click elsewhere in the window
		self.assertFalse(self.popup.is_visible())
		self.assertFalse(self.session.editor.page if self.session.editor.page else False)


class TestLifecycle(SimBase):

	def test_case11_close_main_window_while_editing(self):
		self.hover('Research')
		self.click_into_preview()
		self.preview.textview.get_buffer().user_append('saved at quit\n')
		self.win.close()
		self.assertIn('saved at quit', self.file_text('Research'))

	def test_case11_close_with_failing_save_writes_recovery(self):
		self.hover('Circular:Beta')
		self.click_into_preview()
		self.preview.textview.get_buffer().user_append('rescue me\n')
		page = self.session.editor.page

		def fail(*a, **kw):
			raise OSError('Simulated')

		page.source_file.writelines_with_etag = fail
		self.win.close()
		rec = os.path.join(os.environ['XDG_CACHE_HOME'], 'zim', 'hoveredit-recovery')
		contents = []
		for f in os.listdir(rec):
			with open(os.path.join(rec, f), encoding='utf-8') as fh:
				contents.append(fh.read())
		self.assertTrue(any('rescue me' in c for c in contents))
		self.assertEqual(self.win.navigation.new_windows, []) # no window while quitting

	def test_case12_disable_plugin_while_editing(self):
		self.hover('Research')
		self.click_into_preview()
		self.preview.textview.get_buffer().user_append('saved on disable\n')
		PluginManager.remove_plugin('hoveredit')
		self.assertIn('saved on disable', self.file_text('Research'))
		self.assertTrue(self.popup is None or not self.popup.is_visible())
		self.plugin = PluginManager.load_plugin('hoveredit')

	def test_case12_disable_with_failing_save_opens_native_window(self):
		self.hover('Circular:Beta')
		self.click_into_preview()
		self.preview.textview.get_buffer().user_append('rescue on disable\n')
		page = self.session.editor.page
		page.source_file.writelines_with_etag = lambda *a, **k: (_ for _ in ()).throw(OSError('x'))
		PluginManager.remove_plugin('hoveredit')
		self.assertEqual(self.win.navigation.new_windows, ['Circular:Beta'])
		self.assertTrue(page.modified) # content kept in the shared buffer
		self.plugin = PluginManager.load_plugin('hoveredit')

	def test_only_one_popup_across_windows(self):
		win2 = self.open_window('Research')
		s2 = self.session_for(win2)
		s2.controller.scheduler = self.clock
		self.hover('Circular:Alpha')
		self.assertTrue(self.popup.is_visible())
		self.hover('Circular:Beta', win=win2, session=s2)
		self.assertTrue(s2.popup.is_visible())
		self.assertFalse(self.popup.is_visible())

	def test_same_page_name_in_other_notebook_is_not_shared(self):
		other_nb = _env.open_notebook(_env.copy_test_notebook())
		other_win = fakezim.MainWindow(other_nb, 'Research') # same name, other notebook
		self.assertIsNotNone(other_win)
		self.hover('Research')
		self.assertEqual(self.session.editor.mode, 'edit')

	def test_case15_repeated_open_close_no_growth(self):
		def counts():
			nb_handlers = sum(len(v) for v in self.nb._signal_handlers.values())
			io_handlers = sum(len(v) for v in PluginManager.insertedobjects._signal_handlers.values())
			tv = self.host.textview
			return (nb_handlers, io_handlers, tv.handler_count(), self.win.handler_count(),
				fakezim.PageView.instances, fakegi.Popover.instances)

		pages = ['Research', 'Circular:Alpha', 'Research:Fano Noise', 'Formatting', 'Home']
		self.hover('Research')
		self.key('Escape')
		base = counts()
		tracemalloc.start()
		for i in range(300):
			if i == 50:
				gc.collect()
				snap1 = tracemalloc.take_snapshot()
			self.hover(pages[i % len(pages)])
			if i % 4 == 0:
				self.click_into_preview()
				self.key('Escape')
			else:
				self.leave_link()
				SIM.pointer_widget = None
				self.clock.advance(500)
			self.assertFalse(self.popup.is_visible())
		gc.collect()
		snap2 = tracemalloc.take_snapshot()
		tracemalloc.stop()
		growth = sum(s.size_diff for s in snap2.compare_to(snap1, 'filename'))
		print('\n  MEM python heap growth over 250 preview cycles: %+d bytes' % growth)
		self.assertEqual(counts(), base)
		self.assertEqual(self.clock.pending, 0)
		self.assertLess(growth, 200 * 1024)

	def test_teardown_releases_pageview_handlers(self):
		self.hover('Research')
		self.key('Escape')
		pv = self.preview
		nb_before = sum(len(v) for v in self.nb._signal_handlers.values())
		PluginManager.remove_plugin('hoveredit')
		nb_after = sum(len(v) for v in self.nb._signal_handlers.values())
		self.assertGreaterEqual(nb_before - nb_after, 3) # PageView's 3 notebook closures (+ ours)
		io = [h[2] for hs in PluginManager.insertedobjects._signal_handlers.values() for h in hs]
		self.assertFalse(any(getattr(cb, '__self__', None) is pv for cb in io))
		self.assertTrue(pv.destroyed)
		self.plugin = PluginManager.load_plugin('hoveredit')

	def test_preview_pageview_window_hook_runs_once(self):
		for page in ('Research', 'Circular:Alpha', 'Formatting', 'Research'):
			self.hover(page)
			self.key('Escape')
		self.assertEqual(self.preview.focus_hooks, 1)


if __name__ == '__main__':
	unittest.main()
