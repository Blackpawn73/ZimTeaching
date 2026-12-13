'''Data-integrity tests against the real Zim notebook layer.

The preview editor saves through PageView.save_changes() ->
Notebook.store_page(). These tests exercise exactly those notebook
level code paths of the installed / checked-out Zim version and the
GTK-free parts of the plugin (resolver, recovery, compat). The GTK
TextBuffer itself is not available in this environment; see
tests/gui/README.md for the interactive GUI test script.
'''

import gc
import os
import time
import unittest

import _env

ZIM = _env.setup_zim()


def body(text):
	'''Strip the Zim file header'''
	return text.split('\n\n', 1)[1] if text.startswith('Content-Type') else text


@unittest.skipIf(ZIM is None, 'Zim not importable (set ZIM_SOURCE)')
class StorageBase(unittest.TestCase):

	def setUp(self):
		from zim.notebook import Path
		self.Path = Path
		self.resolver = _env.load_plugin_module('resolver')
		self.recovery = _env.load_plugin_module('recovery')
		self.compat = _env.load_plugin_module('compat')
		self.folder = _env.copy_test_notebook()
		self.notebook = _env.open_notebook(self.folder)

	def file(self, name):
		parts = [p.replace(' ', '_') for p in name.split(':')]
		return os.path.join(self.folder, *parts) + '.txt'

	def read(self, name):
		with open(self.file(name), encoding='utf-8') as fh:
			return fh.read()


class TestNoOpPreviews(StorageBase):

	def test_hovering_all_links_does_not_modify_notebook(self):
		'''Model-level equivalent of opening a preview for every link:
		resolve + get_page + get_parsetree (what PageEditor.attach does
		before handing the page to PageView). Compares bytes and mtimes
		of every file before and after.'''
		before = _env.snapshot(self.folder)
		sources = [p.name for p in self.notebook.pages.walk()]
		self.assertGreater(len(sources), 10)
		n = 0
		for source in sources:
			try:
				page = self.notebook.get_page(self.Path(source))
			except Exception: # e.g. "Not A Wiki Page" (conflicting file)
				continue
			tree = page.get_parsetree()
			if tree is None:
				continue
			for link in tree.iter_href(include_page_local_links=True, include_anchors=True):
				href = link.to_wiki_link() if hasattr(link, 'to_wiki_link') else str(link)
				if not self.resolver.is_page_link(href):
					continue
				t = self.resolver.resolve_target(self.notebook, self.Path(source), href)
				if t.kind == 'page':
					t.page.get_parsetree()
					self.assertFalse(t.page.modified)
				n += 1
		self.assertGreater(n, 20)
		after = _env.snapshot(self.folder)
		self.assertEqual(sorted(before), sorted(after))
		for path in before:
			self.assertEqual(before[path], after[path], path)


class TestSaving(StorageBase):

	def test_case4_5_edit_save_reopen_restart(self):
		page = self.notebook.get_page(self.Path('Research:Fano Noise'))
		tree = page.get_parsetree()
		from zim.formats import get_format
		text = ''.join(get_format('wiki').Dumper().dump(tree))
		text += '\nAdded from preview: see [[Circular:Alpha]].\n'
		page.parse('wiki', text)
		self.assertTrue(page.modified)
		other_before = _env.snapshot(self.folder)
		self.notebook.store_page(page)
		self.assertFalse(page.modified)
		self.assertIn('Added from preview', self.read('Research:Fano Noise'))

		# only the edited file changed
		other_after = _env.snapshot(self.folder)
		changed = [p for p in other_after if other_before.get(p) != other_after[p]]
		self.assertEqual(changed, [os.path.join('Research', 'Fano_Noise.txt')])

		# backlinks updated by the index
		from zim.notebook.index import LINK_DIR_BACKWARD
		sources = [l.source.name for l in self.notebook.links.list_links(
			self.Path('Circular:Alpha'), LINK_DIR_BACKWARD)]
		self.assertIn('Research:Fano Noise', sources)

		# "restart": drop all references, open the notebook again
		del page, tree
		self.notebook = None
		gc.collect()
		nb2 = _env.open_notebook(self.folder)
		page2 = nb2.get_page(self.Path('Research:Fano Noise'))
		self.assertIn('Added from preview', ''.join(page2.dump('wiki')))

	def test_case16_formatting_round_trip(self):
		'''Zim's own parser/dumper (used by the preview editor's save path)
		preserves the content of every test page: parse(dump(tree)) gives
		the same tree, and a second save is byte-identical. (Zim may
		normalize whitespace on the first save, e.g. table padding - the
		same happens when editing in the main window.)'''
		from zim.formats import get_format
		wiki = get_format('wiki')
		normalized = []
		for p in self.notebook.pages.walk():
			try:
				page = self.notebook.get_page(p)
			except Exception:
				continue
			if not page.hascontent:
				continue
			original = body(self.read(p.name))
			tree1 = wiki.Parser().parse(original)
			dump1 = ''.join(wiki.Dumper().dump(tree1))
			tree2 = wiki.Parser().parse(dump1)
			dump2 = ''.join(wiki.Dumper().dump(tree2))
			self.assertEqual(tree1.tostring(), tree2.tostring(), p.name)
			self.assertEqual(dump1, dump2, p.name)
			if dump1 != original:
				normalized.append(p.name)
		print('\n  INFO pages whitespace-normalized by Zim on first save: %s' % (normalized or 'none'))

	def test_external_change_is_never_overwritten(self):
		'''Editing a page whose file changed on disk meanwhile must fail
		instead of overwriting the newer content.'''
		name = 'Research:Photon Detection'
		page = self.notebook.get_page(self.Path(name))
		page.get_parsetree() # loaded -> etag recorded
		time.sleep(0.05)
		external = self.read(name).replace('Open question', 'EXTERNAL EDIT')
		with open(self.file(name), 'w', encoding='utf-8') as fh:
			fh.write(external)

		page.parse('wiki', '====== Photon Detection ======\nEdited in preview\n')
		with self.assertRaises(Exception) as ctx:
			self.notebook.store_page(page)
		self.assertIn(type(ctx.exception).__name__, ('FileChangedError', 'AssertionError'))
		self.assertEqual(self.read(name), external) # newer content kept
		self.assertTrue(page.modified) # edit kept in memory

	def test_get_page_reloads_unmodified_page_after_external_change(self):
		name = 'Circular:Alpha'
		page = self.notebook.get_page(self.Path(name))
		page.get_parsetree()
		time.sleep(0.05)
		with open(self.file(name), 'a', encoding='utf-8') as fh:
			fh.write('External line\n')
		page2 = self.notebook.get_page(self.Path(name)) # what the resolver calls
		self.assertIs(page, page2)
		self.assertIn('External line', ''.join(page2.dump('wiki')))

	def test_case14_simulated_save_failure_is_recoverable(self):
		name = 'Circular:Beta'
		page = self.notebook.get_page(self.Path(name))
		page.get_parsetree()
		page.parse('wiki', '====== Beta ======\nUnsaved precious edit ✓\n')
		original = self.read(name)

		def fail(*a, **kw):
			raise OSError('Simulated disk full')
		page.source_file.writelines_with_etag = fail

		with self.assertRaises(OSError):
			self.notebook.store_page(page)
		self.assertTrue(page.modified)
		self.assertEqual(self.read(name), original)

		rec_dir = os.path.join(_env._state['tmp'], 'recovery-%s' % id(self))
		path = self.recovery.write_recovery_copy(page, self.notebook, folder=rec_dir)
		self.assertIsNotNone(path)
		self.assertTrue(path.startswith(rec_dir))
		self.assertFalse(os.path.commonpath([path, self.folder]) == self.folder)
		with open(path, encoding='utf-8') as fh:
			self.assertIn('Unsaved precious edit ✓', fh.read())
		self.assertEqual(self.read(name), original) # notebook untouched

	def test_unreferenced_page_drops_unsaved_edits(self):
		'''Documents the Zim behaviour that drives the design: the page
		cache is weak, so an editor must keep a reference to a modified
		page until it is saved (PageView does; the plugin only detaches
		after a successful save).'''
		page = self.notebook.get_page(self.Path('Home'))
		page.get_parsetree()
		page.parse('wiki', 'temporary\n')
		ident = id(page)
		del page
		gc.collect()
		page = self.notebook.get_page(self.Path('Home'))
		self.assertFalse(page.modified)
		self.assertNotEqual(''.join(page.dump('wiki')), 'temporary\n')
		self.assertTrue(ident is not None)


class TestRenameDelete(StorageBase):

	def test_case13_signals_fire_before_files_change(self):
		'''The session saves the preview in the "move-page"/"delete-page"
		handlers. Verify that these fire before Zim touches the files, so a
		save there lands in the old file and is moved with it.'''
		name = 'Research:Image Sensors:Readout Chain'
		page = self.notebook.get_page(self.Path(name))
		page.get_parsetree()
		page.parse('wiki', '====== Readout Chain ======\nEdit made in preview\n')
		events = []

		def on_move(nb, path, newpath):
			events.append(('move-page', os.path.exists(self.file(name))))
			if page.modified: # what HoverSession does: save first
				nb.store_page(page)

		self.notebook.connect('move-page', on_move)
		self.notebook.move_page(self.Path(name), self.Path('Research:Readout Chain'), update_links=True)
		self.assertEqual(events, [('move-page', True)])
		self.assertFalse(os.path.exists(self.file(name)))
		self.assertIn('Edit made in preview', self.read('Research:Readout Chain'))
		# links in other pages were updated by Zim (index backlinks)
		from zim.notebook.index import LINK_DIR_BACKWARD
		sources = [l.source.name for l in self.notebook.links.list_links(
			self.Path('Research:Readout Chain'), LINK_DIR_BACKWARD)]
		self.assertIn('Research:Image Sensors', sources)

	def test_delete_signal_before_removal(self):
		name = 'Circular:Alpha'
		seen = []
		self.notebook.connect('delete-page', lambda nb, p: seen.append(os.path.exists(self.file(name))))
		self.notebook.delete_page(self.Path(name))
		self.assertEqual(seen, [True])
		self.assertFalse(os.path.exists(self.file(name)))


class TestCompatHelpers(StorageBase):

	def test_release_zim_signal_handlers(self):
		class Owner(object):
			def handler(self, *a):
				pass
		owner = Owner()
		other = Owner()
		nb = self.notebook

		def closure(*a):
			return owner

		nb.connect('store-page', owner.handler)
		nb.connect('stored-page', closure)
		nb.connect('store-page', other.handler)
		removed = self.compat.release_zim_signal_handlers(nb, (owner,))
		self.assertEqual(removed, 2)
		remaining = [h[2] for hs in nb._signal_handlers.values() for h in hs]
		self.assertNotIn(closure, remaining)
		self.assertIn(other.handler, remaining)

	def test_release_on_unexpected_object(self):
		self.assertEqual(self.compat.release_zim_signal_handlers(object(), ()), 0)


@unittest.skipIf(ZIM is None, 'Zim not importable (set ZIM_SOURCE)')
@unittest.skipIf(hasattr(os, 'geteuid') and os.geteuid() == 0,
	'running as root: file permissions are not enforced')
class TestReadOnly(StorageBase):

	def test_case10_read_only_page(self):
		path = self.file('ReadOnly Test')
		os.chmod(path, 0o444)
		try:
			nb = _env.open_notebook(self.folder)
			page = nb.get_page(self.Path('ReadOnly Test'))
			self.assertTrue(page.readonly)
		finally:
			os.chmod(path, 0o644)

	def test_case10_read_only_notebook(self):
		self.notebook = None # Zim caches Notebook objects per folder (weakly)
		gc.collect()
		modes = {}
		for dirpath, dirnames, filenames in os.walk(self.folder):
			for name in filenames + [None]:
				p = os.path.join(dirpath, name) if name else dirpath
				modes[p] = os.stat(p).st_mode
		try:
			for p in modes:
				os.chmod(p, modes[p] & ~0o222)
			nb = _env.open_notebook(self.folder, index=False)
			self.assertTrue(nb.readonly)
			t = self.resolver.resolve_target(nb, self.Path('Home'), 'Research')
			self.assertTrue(t.page.readonly)
		finally:
			for p in sorted(modes, key=len):
				os.chmod(p, modes[p])


@unittest.skipIf(ZIM is None, 'Zim not importable (set ZIM_SOURCE)')
class TestPerformance(StorageBase):
	'''Timing of the non-GUI part of opening a preview (read + parse).
	Printed for TEST_REPORT.md; only loose upper bounds are asserted.'''

	def measure(self, name, repeat=5):
		times = []
		for i in range(repeat):
			nb = _env.open_notebook(self.folder, index=(i == 0))
			page = nb.get_page(self.Path(name))
			t0 = time.perf_counter()
			t = self.resolver.resolve_target(nb, self.Path('Home'), name)
			t.page.get_parsetree()
			times.append((time.perf_counter() - t0) * 1000)
			del page, t, nb
			gc.collect()
		return min(times), max(times)

	def test_parse_times(self):
		results = {}
		for name in ('Research:Fano Noise', 'Formatting', 'Medium Page', 'Large Page'):
			results[name] = self.measure(name)
		for name, (lo, hi) in results.items():
			size = os.path.getsize(self.file(name))
			print('\n  PERF resolve+parse %-22s %8d bytes  min %7.1f ms  max %7.1f ms' % (name, size, lo, hi), end='')
		print()
		self.assertLess(results['Research:Fano Noise'][0], 150)


if __name__ == '__main__':
	unittest.main()
