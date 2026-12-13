# Copyright 2026 HoverEdit contributors
# License: GPL-2.0-or-later
"""Read Zim's live bindings. Never activate an action from the source window."""
import os

from gi.repository import Gdk, Gtk
from zim.plugins import PluginManager


def _entries():
	entries = {}
	def collect(_data, path, key, mods, changed):
		entries[path] = (key, int(mods), changed)
	if hasattr(Gtk.AccelMap, 'foreach'):
		Gtk.AccelMap.foreach(None, collect)
	return entries


def _entry(entries, path):
	if not path:
		return None
	if path in entries:
		return entries[path]
	found, key = Gtk.AccelMap.lookup_entry(path)
	if found:
		return key.accel_key, int(key.accel_mods), False


def _binding(entries, action):
	# A normal note uses NotebookView. A popover uses PageView.
	# Honor an explicitly unbound key as well as a changed shortcut.
	normal = _entry(entries, '<Actions>/NotebookView/' + action.get_name())
	local = _entry(entries, action.get_accel_path())
	if normal and (normal[2] or not local or not local[2]):
		return normal
	return local


class Bindings:
	def __init__(self, pv):
		self.by_key = {}
		self.labels = {}
		self.mask = int(Gtk.accelerator_get_default_mod_mask())
		entries = _entries()
		actions = [(a, _binding(entries, a)) for a in pv.actiongroup.list_actions()]
		# Explicit changes win over a conflicting default. Inserted objects
		# live in a separate action group that is absent from the preview.
		for action, binding in sorted(actions, key=lambda pair: bool(pair[1] and pair[1][2])):
			self._add(action.get_name(), binding)
		for key, obj in PluginManager.insertedobjects.items():
			path = '<Actions>/inserted_objects/insert_' + obj.name
			self._add('object:' + key, _entry(entries, path))

		self._add('hoveredit_mark_block', _entry(entries,
			'<Actions>/HoverEditPageViewExtension/hoveredit_mark_block'))
		self._add('hoveredit_insert_link', _entry(entries,
			'<Actions>/HoverEditPageViewExtension/hoveredit_insert_link'))
		if hasattr(PluginManager.get('zimfold'), 'attach_popup'):
			for name in ('zimfold_toggle', 'zimfold_collapse', 'zimfold_expand', 'zimfold_lists'):
				self._add(name, _entry(entries, '<Actions>/ZimFoldPageViewExtension/' + name))

		for direction in ('back', 'forward'):
			for suffix in ('', '_alt1'):
				path = '<Actions>/MainWindow/open_page_' + direction + suffix
				self._add('history:' + direction, _entry(entries, path))

	def _add(self, name, binding):
		if binding and binding[0]:
			key = Gdk.keyval_to_lower(binding[0]), binding[1] & self.mask
			if key in self.by_key:
				self.labels.pop(self.by_key[key], None)
			self.by_key[key] = name
			self.labels[name] = key

	def lookup(self, pv, event):
		state = int(event.state)
		if os.name == 'nt' and state & int(Gdk.ModifierType.MOD2_MASK):
			return None  # AltGr on Windows
		mods = state & self.mask
		match = self.by_key.get((Gdk.keyval_to_lower(event.keyval), mods))
		if match is not None or not getattr(event, 'hardware_keycode', 0):
			return match
		# Match non-Latin layouts using the same physical key in group 0.
		try:
			keymap = Gdk.Keymap.get_for_display(pv.get_display())
			ok, kv, _, _, _ = keymap.translate_keyboard_state(
				event.hardware_keycode, Gdk.ModifierType(0), 0)
			if ok:
				return self.by_key.get((Gdk.keyval_to_lower(kv), mods))
		except (AttributeError, TypeError, ValueError):
			pass


def show_labels(menu, bindings):
	"""Display shortcuts without adding a second GTK accelerator."""
	for item in menu.get_children():
		if item.get_submenu():
			show_labels(item.get_submenu(), bindings)
		pair = bindings.labels.get(getattr(item, 'hoveredit_action', None))
		if pair:
			label = item.get_child()
			if hasattr(label, 'set_accel'):
				label.set_accel(pair[0], Gdk.ModifierType(pair[1]))
