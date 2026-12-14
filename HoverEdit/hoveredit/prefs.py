# Copyright 2026 HoverEdit contributors
# License: GPL-2.0-or-later (same as Zim)

'''Preference definitions and defensive validation for HoverEdit.

This module has no GTK or Zim dependencies so it can be unit tested
outside Zim.

Zim itself validates "int" preferences against the (min, max) range
given in the definition and falls back to the default when a value in
preferences.conf is invalid. L{read_settings()} adds a second, defensive
layer so that a broken or hand-edited config can never crash the plugin.
'''

from collections import namedtuple

import builtins
_ = getattr(builtins, '_', None) or (lambda text: text) # Zim installs gettext '_'


# Keys are part of the upgrade contract: never rename them, only add.
DEFAULTS = {
	'max_depth': 4,
	'wrap_history': True,
	'enable_previews': True,
	'attachment_previews': True,
	'web_cards': True,
	'hover_delay_ms': 400,
	'dismiss_delay_ms': 500,
	'window_width': 600,
	'window_height': 400,
	'require_ctrl': False,
	'enable_editing': True,
}

RANGES = {
	'max_depth': (1, 6),
	'hover_delay_ms': (50, 5000),
	'dismiss_delay_ms': (100, 10000),
	'window_width': (240, 4000),
	'window_height': (160, 4000),
}


# Format expected by zim.plugins.PluginClass.plugin_preferences:
# (key, type, label, default) or (key, type, label, default, check)
PLUGIN_PREFERENCES = (
	('wrap_history', 'bool', _('Wrap Back and Forward at the ends of popup history'), DEFAULTS['wrap_history']),
	('max_depth', 'int', _('Maximum preview levels'), DEFAULTS['max_depth'], RANGES['max_depth']),
	('web_cards', 'bool', _('Show web link cards (fetch only on request)'), DEFAULTS['web_cards']),
	('attachment_previews', 'bool', _('Preview local file attachments on hover'), DEFAULTS['attachment_previews']),
	('enable_previews', 'bool', _('Enable hover previews'), DEFAULTS['enable_previews']),
		# T: plugin preference
	('hover_delay_ms', 'int', _('Hover delay (ms)'), DEFAULTS['hover_delay_ms'], RANGES['hover_delay_ms']),
		# T: plugin preference
	('dismiss_delay_ms', 'int', _('Dismissal delay (ms)'), DEFAULTS['dismiss_delay_ms'], RANGES['dismiss_delay_ms']),
		# T: plugin preference
	('window_width', 'int', _('Window width (px)'), DEFAULTS['window_width'], RANGES['window_width']),
		# T: plugin preference
	('window_height', 'int', _('Window height (px)'), DEFAULTS['window_height'], RANGES['window_height']),
		# T: plugin preference
	('require_ctrl', 'bool', _('Require Ctrl while hovering'), DEFAULTS['require_ctrl']),
		# T: plugin preference
	('enable_editing', 'bool', _('Enable editing'), DEFAULTS['enable_editing']),
		# T: plugin preference
)


Settings = namedtuple('Settings', (
	'enable_previews', 'hover_delay_ms', 'dismiss_delay_ms',
	'window_width', 'window_height', 'require_ctrl', 'enable_editing', 'max_depth', 'wrap_history', 'attachment_previews', 'web_cards',
))


def _as_bool(value, default):
	if isinstance(value, bool):
		return value
	if isinstance(value, str):
		v = value.strip().lower()
		if v in ('true', 'yes', '1', 'on'):
			return True
		if v in ('false', 'no', '0', 'off'):
			return False
	if isinstance(value, int):
		return bool(value)
	return default


def _as_int(value, default, lo, hi):
	if isinstance(value, bool): # bool is an int subclass - reject
		return default
	try:
		value = int(value)
	except (TypeError, ValueError, OverflowError):
		return default
	if value < lo:
		return lo
	if value > hi:
		return hi
	return value


def read_settings(preferences):
	'''Return a validated L{Settings} tuple from a mapping.

	Missing keys, wrong types and out-of-range numbers are replaced by
	defaults or clamped. Never raises for any mapping-like input.

	@param preferences: dict-like object, e.g. C{plugin.preferences}
	'''
	def get(key):
		try:
			return preferences[key]
		except Exception:
			return DEFAULTS[key]

	values = {}
	for key, default in DEFAULTS.items():
		raw = get(key)
		if key in RANGES:
			lo, hi = RANGES[key]
			values[key] = _as_int(raw, default, lo, hi)
		else:
			values[key] = _as_bool(raw, default)
	return Settings(**values)


def fit_size(want_w, want_h, avail_w, avail_h, min_w=None, min_h=None):
	'''Fit a requested popup size into the available space.

	Never returns more than the available space and never less than a
	usable minimum (unless the available space itself is smaller).
	'''
	min_w = RANGES['window_width'][0] if min_w is None else min_w
	min_h = RANGES['window_height'][0] if min_h is None else min_h
	avail_w = max(1, int(avail_w))
	avail_h = max(1, int(avail_h))
	w = max(min(int(want_w), avail_w), min(min_w, avail_w))
	h = max(min(int(want_h), avail_h), min(min_h, avail_h))
	return w, h


def choose_vertical_side(link_top, link_bottom, window_height, want_h, margin):
	'''Decide whether the popup goes below or above the link.

	@returns: a tuple C{(side, available_height)} where side is
	C{'below'} or C{'above'}
	'''
	below = window_height - link_bottom - margin
	above = link_top - margin
	if below >= want_h or below >= above:
		return 'below', max(0, below)
	else:
		return 'above', max(0, above)
