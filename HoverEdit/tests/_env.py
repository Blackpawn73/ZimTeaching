'''Test environment helpers for HoverEdit.

- Loads plugin modules by file path, so the pure modules (controller,
  prefs) can be tested without Zim or GTK.
- Makes Zim's non-GUI layer (notebook, index, formats) importable. If
  the real GTK 3 typelib is not available, a minimal stand-in module is
  registered for "gi.repository.Gtk"/"Gdk" *only* so that Zim's
  module-level code (e.g. zim.actions calling Gtk.accelerator_parse)
  can be imported. Nothing in the notebook/storage layer uses GTK.
  Tests that need real GTK widgets are skipped in that case.
- Redirects XDG_* folders to a temporary directory so tests never touch
  the user's Zim configuration or notebooks.

Set ZIM_SOURCE=/path/to/zim-desktop-wiki (a source checkout) to test
against a specific Zim version; otherwise an installed "zim" package is
used if importable.
'''

import os
import sys
import types
import shutil
import tempfile
import importlib.util

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
PLUGIN_DIR = os.path.join(ROOT, 'hoveredit')
NOTEBOOK_TEMPLATE = os.path.join(ROOT, 'test-notebook', 'HoverEditTestNotebook')

_state = {'zim': None, 'gtk_stub': False, 'tmp': None}


def load_plugin_module(name):
	'''Load hoveredit/<name>.py as a standalone module (no package import)'''
	key = 'hoveredit_test_' + name
	if key in sys.modules:
		return sys.modules[key]
	path = os.path.join(PLUGIN_DIR, name + '.py')
	spec = importlib.util.spec_from_file_location(key, path)
	mod = importlib.util.module_from_spec(spec)
	sys.modules[key] = mod
	spec.loader.exec_module(mod)
	return mod


def isolate_xdg():
	return _isolate_xdg()


def _isolate_xdg():
	if _state['tmp'] is None:
		tmp = tempfile.mkdtemp(prefix='hoveredit-test-')
		_state['tmp'] = tmp
		for var in ('XDG_DATA_HOME', 'XDG_CONFIG_HOME', 'XDG_CACHE_HOME'):
			path = os.path.join(tmp, var.lower())
			os.makedirs(path, exist_ok=True)
			os.environ[var] = path
	return _state['tmp']


def _real_gtk_available():
	try:
		import gi
		gi.require_version('Gtk', '3.0')
		from gi.repository import Gtk # noqa: F401
		return True
	except Exception:
		return False


def _install_gtk_stand_in():
	'''Minimal stand-in so that "import zim.notebook" works headless.'''
	import gi
	orig = gi.require_version

	def require_version(ns, version):
		if ns in ('Gtk', 'Gdk'):
			return None
		return orig(ns, version)

	gi.require_version = require_version

	def make(name):
		mod = types.ModuleType('gi.repository.' + name)

		def __getattr__(attr):
			if attr.startswith('__'):
				raise AttributeError(attr)
			return type(attr, (object,), {})

		mod.__getattr__ = __getattr__
		return mod

	gtk = make('Gtk')
	gtk.accelerator_parse = lambda s: (0, 4) # used at import by zim.actions
	sys.modules['gi.repository.Gtk'] = gtk
	sys.modules['gi.repository.Gdk'] = make('Gdk')
	_state['gtk_stub'] = True


def setup_zim(gtk_installer=None):
	'''Import zim (non-GUI layer). Returns the zim module or None.

	@param gtk_installer: optional callable registering fake Gtk/Gdk
	modules (used by the glue simulation instead of the stand-in)
	'''
	if _state['zim'] is not None:
		return _state['zim']
	_isolate_xdg()
	src = os.environ.get('ZIM_SOURCE')
	if src:
		src = os.path.abspath(src)
		if src not in sys.path:
			sys.path.insert(0, src)
		# Zim derives its data dir (templates) from sys.argv[0]
		sys.argv[0] = os.path.join(src, 'zim.py')
	try:
		import gi # noqa: F401
	except Exception:
		return None
	if gtk_installer is not None:
		gtk_installer()
		_state['gtk_stub'] = True
	elif not _real_gtk_available():
		_install_gtk_stand_in()
	try:
		import zim
		import zim.notebook # noqa: F401
		import zim.formats # noqa: F401
	except Exception as err:
		sys.stderr.write('Zim not importable: %s\n' % err)
		return None
	_state['zim'] = zim
	return zim


def zim_available():
	return setup_zim() is not None


def gtk_stubbed():
	return _state['gtk_stub']


def copy_test_notebook():
	'''Copy the example notebook to a fresh temp dir and return its path'''
	tmp = tempfile.mkdtemp(prefix='hoveredit-nb-')
	dst = os.path.join(tmp, 'HoverEditTestNotebook')
	shutil.copytree(NOTEBOOK_TEMPLATE, dst, ignore=shutil.ignore_patterns('.zim'))
	return dst


def open_notebook(path, index=True):
	'''Open a notebook folder with a fresh index in a temp cache'''
	setup_zim()
	from zim.newfs import LocalFolder
	from zim.notebook import Notebook
	nb = Notebook.new_from_dir(LocalFolder(path))
	if index:
		nb.index.check_and_update()
	return nb


def snapshot(folder):
	'''{relative path: (bytes, mtime_ns)} for every file in the notebook
	(excluding Zim's .zim cache folder)'''
	result = {}
	for dirpath, dirnames, filenames in os.walk(folder):
		dirnames[:] = [d for d in dirnames if d != '.zim']
		for fn in filenames:
			p = os.path.join(dirpath, fn)
			with open(p, 'rb') as fh:
				data = fh.read()
			result[os.path.relpath(p, folder)] = (data, os.stat(p).st_mtime_ns)
	return result
