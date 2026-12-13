'''Fake "gi.repository.Gtk" and "gi.repository.Gdk" for the headless
glue simulation (test_session_sim.py).

These fakes model only the GTK behaviour the plugin relies on (widget
tree, popover visibility, window focus, key propagation, signals). They
are *strict*: unknown methods and unknown signal names raise, so typos
in the plugin are caught. Method names follow GTK 3.24 (verified
against the GTK headers, see TEST_REPORT.md). They cannot detect wrong
GTK *behaviour* assumptions - that needs the real-GTK test in tests/gui.
'''

import os
import sys
import types
import enum


# ----------------------------------------------------------------------
# Gdk

class ModifierType(enum.IntFlag):
	SHIFT_MASK = 1
	LOCK_MASK = 2
	CONTROL_MASK = 4
	MOD1_MASK = 8
	MOD2_MASK = 16
	BUTTON1_MASK = 256
	BUTTON2_MASK = 512
	BUTTON3_MASK = 1024
	SUPER_MASK = 1 << 26
	HYPER_MASK = 1 << 27
	META_MASK = 1 << 28


class EventMask(enum.IntFlag):
	POINTER_MOTION_MASK = 4
	BUTTON_PRESS_MASK = 256
	BUTTON_RELEASE_MASK = 512
	ENTER_NOTIFY_MASK = 4096
	LEAVE_NOTIFY_MASK = 8192
	SCROLL_MASK = 2097152


class NotifyType(enum.IntEnum):
	ANCESTOR = 0
	VIRTUAL = 1
	INFERIOR = 2
	NONLINEAR = 3


KEYVALS = {
	'Escape': 0xff1b, 'Tab': 0xff09, 'Return': 0xff0d,
	'Shift_L': 0xffe1, 'Shift_R': 0xffe2, 'Control_L': 0xffe3, 'Control_R': 0xffe4,
	'Caps_Lock': 0xffe5, 'Meta_L': 0xffe7, 'Meta_R': 0xffe8, 'Alt_L': 0xffe9,
	'Alt_R': 0xffea, 'Super_L': 0xffeb, 'Super_R': 0xffec, 'Hyper_L': 0xffed,
	'Hyper_R': 0xffee, 'ISO_Level3_Shift': 0xfe03, 'Num_Lock': 0xff7f,
	'F1': 0xffbe, 'F2': 0xffbf, 'F5': 0xffc2, 'F35': 0xffe0,
}
for _c in 'abcdefghijklmnopqrstuvwxyz':
	KEYVALS[_c] = ord(_c)
	KEYVALS[_c.upper()] = ord(_c.upper())


def keyval_from_name(name):
	return KEYVALS.get(name, 0)


def keyval_to_lower(kv):
	if 0x41 <= kv <= 0x5a:
		return kv + 32
	return kv


class Rectangle(object):
	def __init__(self):
		self.x = self.y = self.width = self.height = 0


class Cursor(object):
	@staticmethod
	def new_from_name(display, name):
		return Cursor()


class _Keymap(object):
	def translate_keyboard_state(self, keycode, state, group):
		return (True, keycode, 0, 0, 0) # keycode == keyval in the fake

	def get_modifier_state(self):
		return SIM.modifier_state


class Keymap(object):
	@staticmethod
	def get_for_display(display):
		return _Keymap()


class _Display(object):
	def get_default_seat(self):
		return _Seat()


class _Seat(object):
	def get_pointer(self):
		return 'pointer-device'


class GdkWindow(object):
	def __init__(self, widget):
		self.widget = widget
		self.cursor = None

	def get_display(self):
		return _Display()

	def get_width(self):
		return self.widget.get_allocated_width()

	def get_height(self):
		return self.widget.get_allocated_height()

	def set_cursor(self, cursor):
		self.cursor = cursor

	def get_device_position(self, device):
		x, y = SIM.pointer_in_widget(self.widget)
		return (None, x, y, 0)


class Event(object):
	def __init__(self, keyval=0, state=0, detail=NotifyType.NONLINEAR, button=1, x_root=0.0, y_root=0.0):
		self.keyval = keyval
		self.state = state
		self.hardware_keycode = keyval
		self.detail = detail
		self.button = button
		self.x_root = x_root
		self.y_root = y_root

	def get_state(self):
		return (True, self.state)


class _Sim(object):
	'''Global simulation state (pointer, modifiers, current event)'''

	def __init__(self):
		self.reset()

	def reset(self):
		self.current_event = None
		self.modifier_state = 0
		self.pointer_widget = None # widget the pointer is over
		self.accel_map = {}

	def pointer_in_widget(self, widget):
		w = self.pointer_widget
		if w is not None and (w is widget or w.is_ancestor(widget)):
			return (5, 5)
		return (-100, -100)


SIM = _Sim()


# ----------------------------------------------------------------------
# Gtk

class _Signals(object):
	SIGNALS = set()

	def _signal_names(self):
		names = set()
		for klass in type(self).__mro__:
			names |= getattr(klass, 'SIGNALS', set())
		return names

	def connect(self, name, callback, *extra):
		if name not in self._signal_names():
			raise TypeError('%r: unknown signal name: %s' % (self, name))
		if not hasattr(self, '_handlers'):
			self._handlers = []
			self._next_id = 1
		hid = self._next_id
		self._next_id += 1
		self._handlers.append((hid, name, callback, extra))
		return hid

	connect_after = connect

	def disconnect(self, hid):
		handlers = getattr(self, '_handlers', [])
		for i, h in enumerate(handlers):
			if h[0] == hid:
				del handlers[i]
				return
		raise ValueError('no handler %r' % hid)

	def disconnect_by_func(self, func):
		handlers = getattr(self, '_handlers', [])
		before = len(handlers)
		handlers[:] = [h for h in handlers if h[2] != func]
		if len(handlers) == before:
			raise TypeError('nothing connected')

	def handler_count(self, name=None):
		return len([h for h in getattr(self, '_handlers', []) if name is None or h[1] == name])

	def emit(self, name, *args):
		'''Call handlers in order; stop at the first truthy return
		(models boolean event signals)'''
		for hid, n, cb, extra in list(getattr(self, '_handlers', [])):
			if n == name:
				r = cb(self, *(args + extra))
				if r:
					return r
		return None


class StyleContext(object):
	def __init__(self):
		self.classes = set()

	def add_class(self, name):
		self.classes.add(name)

	def get_color(self, state):
		return types.SimpleNamespace(red=0, green=0, blue=0, alpha=1)

	def get_state(self):
		return 0


class Widget(_Signals):
	SIGNALS = {
		'destroy', 'enter-notify-event', 'leave-notify-event', 'button-press-event',
		'button-release-event', 'motion-notify-event', 'key-press-event',
		'scroll-event', 'drag-begin', 'realize', 'draw', 'focus-in-event', 'focus-out-event',
	}

	def __init__(self, *a, **kw):
		self.parent = None
		self.children = []
		self.visible = False
		self.no_show_all = False
		self.sensitive = True
		self.size_request = (-1, -1)
		self.alloc = (400, 300)
		self.props = {}
		self._style = StyleContext()
		self.destroyed = False
		self.events = 0

	# hierarchy
	def _adopt(self, child):
		child.parent = self
		self.children.append(child)

	def add(self, child):
		self._adopt(child)

	def pack_start(self, child, expand=True, fill=True, padding=0):
		self._adopt(child)

	def pack_end(self, child, expand=True, fill=True, padding=0):
		self._adopt(child)

	def remove(self, child):
		self.children.remove(child)
		child.parent = None

	def get_parent(self):
		return self.parent

	def get_toplevel(self):
		w = self
		while w.parent is not None:
			w = w.parent
		return w

	def is_ancestor(self, ancestor):
		w = self.parent
		while w is not None:
			if w is ancestor:
				return True
			w = w.parent
		return False

	def translate_coordinates(self, dest, x, y):
		return (x, y)

	# visibility
	def show(self):
		self.visible = True

	def hide(self):
		self.visible = False

	def show_all(self):
		if self.no_show_all:
			return
		self.visible = True
		for c in self.children:
			c.show_all()

	def get_visible(self):
		return self.visible

	def set_no_show_all(self, v):
		self.no_show_all = v

	def destroy(self):
		self.destroyed = True
		self.emit('destroy')

	# misc
	def get_style_context(self):
		return self._style

	def get_window(self):
		return GdkWindow(self)

	def get_display(self):
		return _Display()

	def add_events(self, mask):
		self.events |= int(mask)

	def set_size_request(self, w, h):
		self.size_request = (w, h)
		self.alloc = (w if w > 0 else self.alloc[0], h if h > 0 else self.alloc[1])

	def get_size_request(self):
		return self.size_request

	def get_allocated_width(self):
		return self.alloc[0]

	def get_allocated_height(self):
		return self.alloc[1]

	def get_allocation(self):
		return types.SimpleNamespace(x=0, y=0, width=self.alloc[0], height=self.alloc[1])

	def grab_focus(self):
		top = self.get_toplevel()
		if isinstance(top, Window):
			top.set_focus(self)

	def get_sensitive(self):
		return self.sensitive

	def set_sensitive(self, v):
		self.sensitive = v

	def get_pointer(self):
		return SIM.pointer_in_widget(self)

	def _set(name):
		def setter(self, *args):
			self.props[name] = args[0] if len(args) == 1 else args
		return setter

	for _n in ('border_width', 'hexpand', 'vexpand', 'halign', 'valign', 'tooltip_text',
			'focus_on_click', 'xalign', 'ellipsize', 'line_wrap', 'justify', 'relief', 'label'):
		locals()['set_' + _n] = _set(_n)
	del _n

	def get_tooltip_text(self):
		return self.props.get('tooltip_text')


class Window(Widget):
	SIGNALS = {'set-focus', 'delete-event'}

	def __init__(self, *a, **kw):
		Widget.__init__(self)
		self.focus = None
		self.alloc = (1200, 800)

	def set_focus(self, widget):
		if widget is not self.focus:
			self.focus = widget
			self.emit('set-focus', widget)

	def get_focus(self):
		return self.focus

	def propagate_key_event(self, event):
		w = self.focus
		while w is not None and w is not self:
			if w.emit('key-press-event', event):
				return True
			handler = getattr(w, 'do_key_press', None)
			if handler is not None and handler(event):
				return True
			w = w.parent
		return False

	def dispatch_key(self, event):
		'''Model of gtk_window_key_press_event preceded by user handlers:
		handlers connected to the window run first; if none handles the
		event, window accelerators (modelled by self.accelerators) run,
		then propagation to the focus widget.'''
		if self.emit('key-press-event', event):
			return 'window-handler'
		for (kv, mods), cb in getattr(self, 'accelerators', {}).items():
			if keyval_to_lower(event.keyval) == kv and (int(event.state) & int(accelerator_get_default_mod_mask())) == mods:
				cb()
				return 'accelerator'
		if self.propagate_key_event(event):
			return 'focus-widget'
		return None


class Box(Widget):
	def __init__(self, orientation=None, spacing=0):
		Widget.__init__(self)


class Label(Widget):
	def __init__(self, label=''):
		Widget.__init__(self)
		self.text = label
		self.markup = None

	def set_text(self, t):
		self.text = t

	def get_text(self):
		return self.text

	def set_markup(self, m):
		self.markup = m


class Button(Widget):
	SIGNALS = {'clicked'}

	@classmethod
	def new_from_icon_name(cls, name, size):
		b = cls()
		b.icon = name
		return b

	def click(self):
		self.emit('clicked')


class Separator(Widget):
	def __init__(self, orientation=None):
		Widget.__init__(self)


class DrawingArea(Widget):
	pass


class EventBox(Widget):
	pass


class Popover(Widget):
	SIGNALS = {'closed'}
	instances = 0

	def __init__(self):
		Widget.__init__(self)
		Popover.instances += 1
		self.relative_to = None
		self.modal = True
		self.position = None
		self.pointing_to = None
		self.constrain = None

	def set_relative_to(self, widget):
		self.relative_to = widget
		top = widget.get_toplevel()
		self.parent = top # like _gtk_window_add_popover

	def set_modal(self, v):
		self.modal = v

	def set_position(self, p):
		self.position = p

	def set_constrain_to(self, c):
		self.constrain = c

	def set_pointing_to(self, rect):
		self.pointing_to = rect

	def popup(self):
		self.visible = True

	def hide(self):
		if self.visible:
			self.visible = False
			self.emit('closed')

	def show(self):
		self.visible = True


class _Enum(object):
	def __init__(self, **kw):
		self.__dict__.update(kw)


Orientation = _Enum(HORIZONTAL=0, VERTICAL=1)
PositionType = _Enum(LEFT=0, RIGHT=1, TOP=2, BOTTOM=3)
PopoverConstraint = _Enum(NONE=0, WINDOW=1)
IconSize = _Enum(MENU=1, BUTTON=4)
ReliefStyle = _Enum(NORMAL=0, NONE=2)
Align = _Enum(FILL=0, START=1, END=2, CENTER=3)
Justification = _Enum(LEFT=0, RIGHT=1, CENTER=2)
TextWindowType = _Enum(WIDGET=1, TEXT=2)


def accelerator_get_default_mod_mask():
	return (ModifierType.CONTROL_MASK | ModifierType.SHIFT_MASK | ModifierType.MOD1_MASK
		| ModifierType.SUPER_MASK | ModifierType.HYPER_MASK | ModifierType.META_MASK)


def accelerator_parse(accel):
	mods = 0
	if '<Primary>' in accel or '<ctrl>' in accel.lower() or '<control>' in accel.lower():
		mods |= ModifierType.CONTROL_MASK
	if '<shift>' in accel.lower():
		mods |= ModifierType.SHIFT_MASK
	key = accel.split('>')[-1]
	return (keyval_to_lower(keyval_from_name(key)), mods)


def get_current_event():
	return SIM.current_event


class AccelKey(object):
	def __init__(self, key, mods):
		self.accel_key = key
		self.accel_mods = mods


class AccelMap(object):
	@staticmethod
	def lookup_entry(path):
		if path in SIM.accel_map:
			k, m = SIM.accel_map[path]
			return (True, AccelKey(k, m))
		return (False, None)


class Action(_Signals):
	SIGNALS = {'activate'}

	def __init__(self, name, callback, accel=None, group='PageView'):
		self.name = name
		self.callback = callback
		self.sensitive = True
		self.path = '<Actions>/%s/%s' % (group, name)
		if accel:
			SIM.accel_map[self.path] = accelerator_parse(accel)

	def get_accel_path(self):
		return self.path

	def is_sensitive(self):
		return self.sensitive

	def set_sensitive(self, v):
		self.sensitive = v

	def activate(self):
		if self.sensitive:
			self.callback()

	def get_name(self):
		return self.name


class ActionGroup(object):
	def __init__(self, actions):
		self._actions = list(actions)

	def get_action(self, name):
		return next((a for a in self._actions if a.get_name() == name), None)

	def list_actions(self):
		return list(self._actions)


def install():
	'''Register the fakes as gi.repository.Gtk / Gdk'''
	import gi
	orig = gi.require_version

	def require_version(ns, version):
		if ns in ('Gtk', 'Gdk'):
			return None
		return orig(ns, version)

	gi.require_version = require_version

	gtk = types.ModuleType('gi.repository.Gtk')
	gdk = types.ModuleType('gi.repository.Gdk')
	this = sys.modules[__name__]
	for name in ('Widget', 'Window', 'Box', 'Label', 'Button', 'Separator', 'DrawingArea',
			'EventBox', 'Popover', 'Orientation', 'PositionType', 'PopoverConstraint',
			'IconSize', 'ReliefStyle', 'Align', 'Justification', 'TextWindowType',
			'accelerator_get_default_mod_mask', 'accelerator_parse', 'get_current_event',
			'AccelMap', 'AccelKey', 'Action', 'ActionGroup'):
		setattr(gtk, name, getattr(this, name))
	for name in ('ModifierType', 'EventMask', 'NotifyType', 'Rectangle', 'Cursor',
			'Keymap', 'keyval_from_name', 'keyval_to_lower', 'Event'):
		setattr(gdk, name, getattr(this, name))

	# Anything else Zim's non-GUI modules touch at import time
	def permissive(mod):
		# Zim's own modules touch many Gtk names at import time; the
		# plugin must only use names modelled above (strict for plugin)
		def __getattr__(attr):
			if attr.startswith('__'):
				raise AttributeError(attr)
			caller = sys._getframe(1).f_code.co_filename
			if os.sep + 'hoveredit' + os.sep in caller:
				raise AttributeError('fake %s has no attribute %r (used by plugin)' % (mod.__name__, attr))
			return type(attr, (object,), {})
		mod.__getattr__ = __getattr__

	permissive(gtk)
	permissive(gdk)
	sys.modules['gi.repository.Gtk'] = gtk
	sys.modules['gi.repository.Gdk'] = gdk
	import gi.repository
	gi.repository.Gtk = gtk
	gi.repository.Gdk = gdk
	return gtk, gdk
