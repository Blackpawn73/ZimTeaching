'''Link classification and resolution against the real Zim notebook layer
(zim.notebook, index, link resolution). Uses a temporary copy of the
example notebook.'''

import os
import unittest

import _env

ZIM = _env.setup_zim()


@unittest.skipIf(ZIM is None, 'Zim not importable (set ZIM_SOURCE)')
class TestLinkClassification(unittest.TestCase):

	@classmethod
	def setUpClass(cls):
		cls.resolver = _env.load_plugin_module('resolver')

	def test_page_links(self):
		for href in ('Research', 'Research:Image Sensors', ':Research:Fano Noise',
				'+Child', 'Fano Noise', 'Semiconductor Physics#bandgap', '#overview',
				'Unicode Ünïcødé', 'Circular:Alpha'):
			self.assertTrue(self.resolver.is_page_link(href), href)

	def test_ignored_links(self):
		for href in ('https://zim-wiki.org', 'http://example.org/x', 'www.example.org',
				'mailto:someone@example.org', 'someone@example.org',
				'file:///tmp/example.txt', './notes.pdf', '../x.png', '/etc/hosts',
				'~/file.txt', 'C:\\Users\\x.txt', '\\\\server\\share', 'wp?Fano factor',
				'zim+file:///tmp/nb?Page', 'mid:abc@host', '', None):
			self.assertFalse(self.resolver.is_page_link(href), href)

	def test_href_from_link_data(self):
		r = self.resolver
		self.assertEqual(r.href_from_link({'href': 'Research', 'text': 'custom label'}), 'Research')
		self.assertEqual(r.href_from_link({'href': '  Research  '}), 'Research')
		self.assertEqual(r.href_from_link('Research'), 'Research')
		self.assertIsNone(r.href_from_link({'href': None}))
		self.assertIsNone(r.href_from_link({}))
		self.assertIsNone(r.href_from_link(42))


@unittest.skipIf(ZIM is None, 'Zim not importable (set ZIM_SOURCE)')
class TestResolution(unittest.TestCase):

	@classmethod
	def setUpClass(cls):
		cls.resolver = _env.load_plugin_module('resolver')
		cls.folder = _env.copy_test_notebook()
		cls.notebook = _env.open_notebook(cls.folder)
		from zim.notebook import Path
		cls.Path = Path

	def resolve(self, source, href):
		return self.resolver.resolve_target(self.notebook, self.Path(source), href)

	def check(self, source, href, kind, name, anchor=None):
		t = self.resolve(source, href)
		self.assertEqual(t.kind, kind, (source, href, t))
		if name is not None:
			self.assertEqual(t.path.name, name, (source, href))
		self.assertEqual(t.anchor, anchor, (source, href))
		return t

	def test_plain_and_custom_label(self):
		self.check('Home', 'Research', 'page', 'Research')
		# custom label: only the href matters
		self.check('Home', 'Research:Image Sensors', 'page', 'Research:Image Sensors')

	def test_absolute(self):
		self.check('Research:Image Sensors', ':Research:Semiconductor Physics', 'page', 'Research:Semiconductor Physics')
		self.check('Home', ':Research:Fano Noise', 'page', 'Research:Fano Noise')

	def test_relative_child(self):
		self.check('Research', '+Image Sensors', 'page', 'Research:Image Sensors')
		self.check('Research:Image Sensors', '+Readout Chain', 'page', 'Research:Image Sensors:Readout Chain')

	def test_floating_sibling_and_upward(self):
		self.check('Research:Image Sensors', 'Fano Noise', 'page', 'Research:Fano Noise')
		self.check('Research:Image Sensors:Readout Chain', 'Research:Fano Noise', 'page', 'Research:Fano Noise')
		self.check('Circular:Beta', 'Alpha', 'page', 'Circular:Alpha')

	def test_anchors(self):
		self.check('Home', 'Research:Semiconductor Physics#bandgap', 'page', 'Research:Semiconductor Physics', 'bandgap')
		self.check('Research:Fano Noise', 'Semiconductor Physics#bandgap', 'page', 'Research:Semiconductor Physics', 'bandgap')

	def test_self_references(self):
		self.check('Home', 'Home', 'page', 'Home')
		self.check('Research:Image Sensors', 'Image Sensors', 'page', 'Research:Image Sensors')
		self.check('Research:Image Sensors', '#overview', 'page', 'Research:Image Sensors', 'overview')
		self.check('Circular:Beta', ':Circular:Beta', 'page', 'Circular:Beta')

	def test_unicode(self):
		self.check('Home', 'Unicode Ünïcødé', 'page', 'Unicode Ünïcødé')

	def test_missing_pages_are_not_created(self):
		before = _env.snapshot(self.folder)
		t = self.check('Home', 'Research:Dark Current', 'missing', 'Research:Dark Current')
		self.assertFalse(t.page.hascontent)
		self.check('Research:Photon Detection', 'Research:Dark Current', 'missing', 'Research:Dark Current')
		self.check('Home', 'Nowhere At All', 'missing', 'Nowhere At All')
		after = _env.snapshot(self.folder)
		self.assertEqual(before, after)
		self.assertFalse(os.path.exists(os.path.join(self.folder, 'Research', 'Dark_Current.txt')))

	def test_namespace_without_content_is_missing(self):
		# "Circular" only has children, no own file
		t = self.check('Home', 'Circular', 'missing', 'Circular')
		self.assertTrue(t.page.haschildren)

	def test_not_a_wiki_file(self):
		t = self.resolve('Home', 'Not A Wiki Page')
		self.assertEqual(t.kind, 'unavailable')
		self.assertIn('not a wiki page', t.reason)

	def test_invalid_name(self):
		t = self.resolve('Home', '::')
		self.assertIn(t.kind, ('unavailable', 'missing'))

	def test_same_page_object_as_other_views(self):
		# Zim keeps one Page object per name while referenced: the preview
		# shares it (and its TextBuffer) with every other view
		t1 = self.resolve('Home', 'Research')
		page = self.notebook.get_page(self.Path('Research'))
		self.assertIs(t1.page, page)

	def test_source_size_and_buffer_probe(self):
		t = self.resolve('Home', 'Large Page')
		self.assertGreater(self.resolver.source_size(t.page), 512 * 1024)
		self.assertFalse(self.resolver.has_loaded_buffer(t.page))
		t = self.resolve('Home', 'Research:Dark Current')
		self.assertEqual(self.resolver.source_size(t.page), 0)


if __name__ == '__main__':
	unittest.main()
