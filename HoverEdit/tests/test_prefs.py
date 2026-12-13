import unittest

from _env import load_plugin_module

prefs = load_plugin_module('prefs')


class TestReadSettings(unittest.TestCase):

	def test_defaults_match_specification(self):
		s = prefs.read_settings({})
		self.assertEqual(s.enable_previews, True)
		self.assertEqual(s.hover_delay_ms, 400)
		self.assertEqual(s.dismiss_delay_ms, 500)
		self.assertEqual(s.window_width, 600)
		self.assertEqual(s.window_height, 400)
		self.assertEqual(s.require_ctrl, False)
		self.assertEqual(s.enable_editing, True)

	def test_plugin_preferences_tuple_format(self):
		# Format required by zim.plugins.PluginClass: 4- or 5-tuples,
		# 'int' entries must carry a (min, max) check
		keys = set()
		for pref in prefs.PLUGIN_PREFERENCES:
			self.assertIn(len(pref), (4, 5))
			key, type_, label, default = pref[:4]
			keys.add(key)
			self.assertEqual(default, prefs.DEFAULTS[key])
			if type_ == 'int':
				self.assertEqual(len(pref), 5)
				lo, hi = pref[4]
				self.assertTrue(lo <= default <= hi)
			else:
				self.assertEqual(type_, 'bool')
		self.assertEqual(keys, set(prefs.DEFAULTS))

	def test_invalid_values_fall_back_or_clamp(self):
		s = prefs.read_settings({
			'enable_previews': 'nonsense',
			'hover_delay_ms': 'abc',
			'dismiss_delay_ms': -5,
			'window_width': 10 ** 9,
			'window_height': None,
			'require_ctrl': 'true',
			'enable_editing': 0,
		})
		self.assertEqual(s.enable_previews, True) # default
		self.assertEqual(s.hover_delay_ms, 400) # default
		self.assertEqual(s.dismiss_delay_ms, prefs.RANGES['dismiss_delay_ms'][0])
		self.assertEqual(s.window_width, prefs.RANGES['window_width'][1])
		self.assertEqual(s.window_height, 400)
		self.assertEqual(s.require_ctrl, True)
		self.assertEqual(s.enable_editing, False)

	def test_bool_is_not_accepted_as_int(self):
		s = prefs.read_settings({'hover_delay_ms': True})
		self.assertEqual(s.hover_delay_ms, 400)

	def test_mapping_that_raises(self):
		class Broken(object):
			def __getitem__(self, key):
				raise RuntimeError('broken config')
		s = prefs.read_settings(Broken())
		self.assertEqual(s, prefs.read_settings({}))

	def test_string_numbers(self):
		s = prefs.read_settings({'hover_delay_ms': '250', 'window_width': ' 800 '})
		self.assertEqual(s.hover_delay_ms, 250)
		self.assertEqual(s.window_width, 800)


class TestGeometry(unittest.TestCase):

	def test_fit_size_inside_window(self):
		self.assertEqual(prefs.fit_size(600, 400, 1200, 900), (600, 400))

	def test_fit_size_small_window(self):
		self.assertEqual(prefs.fit_size(600, 400, 500, 300), (500, 300))

	def test_fit_size_keeps_minimum_when_possible(self):
		w, h = prefs.fit_size(10, 10, 1000, 1000)
		self.assertEqual((w, h), (prefs.RANGES['window_width'][0], prefs.RANGES['window_height'][0]))

	def test_fit_size_never_exceeds_available(self):
		for avail in ((100, 80), (1, 1), (0, 0), (-50, 30)):
			w, h = prefs.fit_size(600, 400, *avail)
			self.assertLessEqual(w, max(1, avail[0]))
			self.assertLessEqual(h, max(1, avail[1]))
			self.assertGreaterEqual(w, 1)
			self.assertGreaterEqual(h, 1)

	def test_choose_side(self):
		# plenty of space below
		self.assertEqual(prefs.choose_vertical_side(100, 120, 1000, 400, 12)[0], 'below')
		# link near bottom: above
		side, avail = prefs.choose_vertical_side(900, 920, 1000, 400, 12)
		self.assertEqual(side, 'above')
		self.assertEqual(avail, 888)
		# neither fits: pick the larger
		side, avail = prefs.choose_vertical_side(200, 220, 500, 400, 12)
		self.assertEqual(side, 'below')
		self.assertEqual(avail, 268)


if __name__ == '__main__':
	unittest.main()
