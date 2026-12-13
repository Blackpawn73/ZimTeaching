# Copyright 2026 HoverEdit contributors
# License: GPL-2.0-or-later
"""Build a menu for one specific embedded PageView, never the main window."""

import builtins
from gi.repository import Gtk, Gdk
from zim.plugins import PluginManager

_ = getattr(builtins, '_', None) or (lambda text: text)

# Use native action labels where available, including Zim translations.
GROUPS = (
	('insert_link', 'show_insert_image', 'attach_file'),
	('insert_bullet_list', 'insert_numbered_list', 'insert_checkbox_list', 'insert_line'),
	('insert_date', 'insert_text_from_file'),
)
FORMATS = (
	'apply_format_strong', 'apply_format_emphasis', 'apply_format_mark',
	'apply_format_strike', 'apply_format_code', 'apply_format_sub', 'apply_format_sup',
	'apply_format_h1', 'apply_format_h2', 'apply_format_h3', 'apply_format_h4',
	'apply_format_h5', 'clear_heading_format', 'clear_formatting',
)
NATIVE = frozenset(name for group in (*GROUPS, FORMATS) for name in group)


def _item(menu, label, name, activate):
	item = Gtk.MenuItem.new_with_mnemonic(label)
	item.hoveredit_action = name
	item.connect('activate', lambda *args: activate(name))
	menu.append(item)
	return item


def _native_group(pv, names, menu, activate):
	for name in names:
		action = pv.actiongroup.get_action(name)
		if action is not None and callable(getattr(pv, name, None)):
			_item(menu, action.get_label() or name, name, activate)


def build_menu(pv, activate):
	menu = Gtk.Menu()
	_native_group(pv, GROUPS[0], menu, activate)
	_item(menu, _('Page or Heading Link…'), 'hoveredit_insert_link', activate)
	_item(menu, _('Mark Stable Block…'), 'hoveredit_mark_block', activate)
	objects = sorted(PluginManager.insertedobjects.items(),
		key=lambda pair: pair[1].label.replace('_', '').casefold())
	if objects:
		menu.append(Gtk.SeparatorMenuItem())
		for key, obj in objects:
			_item(menu, obj.label, 'object:' + key, activate)
	for names in GROUPS[1:]:
		menu.append(Gtk.SeparatorMenuItem())
		_native_group(pv, names, menu, activate)
	submenu = Gtk.Menu()
	_native_group(pv, FORMATS, submenu, activate)
	if submenu.get_children():
		menu.append(Gtk.SeparatorMenuItem())
		item = Gtk.MenuItem.new_with_label(_('Format'))
		item.set_submenu(submenu)
		menu.append(item)
	menu.show_all()
	return menu


def invoke(pv, page, name, valid):
	"""Use the same page-bound methods as Zim's Insert menu."""
	if not valid():
		return False
	if name == 'hoveredit_insert_link':
		from .picker import choose_link
		return choose_link(pv, valid)
	if name == 'hoveredit_mark_block':
		from .mark import mark_block
		return mark_block(pv, valid)
	if name in NATIVE:
		getattr(pv, name)()
		return True
	if not name.startswith('object:'):
		return False
	key = name.partition(':')[2]
	otype = PluginManager.insertedobjects.get(key)
	if otype is None:
		return False
	try:
		model = otype.new_model_interactive(pv, pv.notebook, page)
	except ValueError:
		return False  # Zim's cancellation contract
	if model is None or not valid() or PluginManager.insertedobjects.get(key) is not otype:
		return False
	# Legacy image generators can return an empty model on Cancel.
	# Inserting it would create a broken image, even on a new page.
	script = getattr(model, 'script_file', None)
	if script is not None and not script.exists():
		return False
	if hasattr(model, 'generator') and script is None:
		if not getattr(model, 'data', None) and not getattr(model, 'image_file', None):
			return False
	pv.insert_object_model(otype, model)
	return True


def popup_at(menu, button):
	if hasattr(menu, 'popup_at_widget'):
		menu.popup_at_widget(button, Gdk.Gravity.SOUTH_WEST, Gdk.Gravity.NORTH_WEST,
			Gtk.get_current_event())
	else:
		menu.popup(None, None, None, None, 0, Gtk.get_current_event_time())
