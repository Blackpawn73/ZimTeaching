"""Isolated configuration and notebook for real Zim/GTK tests."""
import os, sys, shutil, tempfile, time, atexit
from pathlib import Path
root = Path(__file__).resolve().parents[1]
shared = os.getenv('ZIMFOLD_TEST_PROFILE')
tmp = Path(shared) if shared else Path(tempfile.mkdtemp(prefix='zimfold-check-'))
if not shared:
    atexit.register(shutil.rmtree,tmp,ignore_errors=True)
for var in ('XDG_DATA_HOME','XDG_CONFIG_HOME','XDG_CACHE_HOME'):
    os.environ[var]=str(tmp/var)
    (tmp/var).mkdir(exist_ok=True)
plugins=tmp/'XDG_DATA_HOME'/'zim'/'plugins'
if not (plugins/'zimfold').exists():
    shutil.copytree(root/'zimfold', plugins/'zimfold')
if os.getenv('HOVEREDIT_SOURCE') and not (plugins/'hoveredit').exists():
    shutil.copytree(os.environ['HOVEREDIT_SOURCE'],plugins/'hoveredit')
folder=tmp/os.getenv('ZIMFOLD_TEST_BOOK','notebook')
if not folder.exists():
    shutil.copytree(root/'Demo',folder)
if os.environ.get('ZIM_SOURCE'):
    sys.path.insert(0,os.environ['ZIM_SOURCE'])
    sys.argv[0]=sys.path[0]+'/zim.py'
import gi
gi.require_version('Gtk','3.0')
gi.require_version('Gdk','3.0')
from gi.repository import Gtk, Gdk
import zim.gui.widgets
from zim.newfs import LocalFolder
from zim.notebook import Notebook,Path as PagePath
from zim.plugins import PluginManager as pm,find_extension
from zim.gui.mainwindow import MainWindow
zim.gui.widgets.TEST_MODE=True
dialogs=[]
def handle(d):
    dialogs.append(type(d).__name__)
    d.destroy()
zim.gui.widgets.TEST_MODE_RUN_CB=handle
def pump(ms=180):
    stop=time.monotonic()+ms/1000.
    while time.monotonic()<stop:
        for i in range(60):
            if Gtk.events_pending():
                Gtk.main_iteration_do(False)
            else:
                break
        time.sleep(.003)

def extension(pv):
    return find_extension(pv,sys.modules['zim.plugins.zimfold'].ZimFoldPageViewExtension)

def launch():
    global win,pv,tv,nb,ext
    pm.load_plugin('tableeditor')
    if os.getenv('HOVEREDIT_SOURCE'):
        pm.load_plugin('hoveredit')
    pm.load_plugin('zimfold')
    nb=Notebook.new_from_dir(LocalFolder(str(folder)))
    nb.index.check_and_update()
    win=MainWindow(nb,page=PagePath('Home'))
    win.init_uistate()
    win.set_default_size(980,710)
    Gtk.Window.show_all(win)
    Gtk.Window.present(win)
    pump(480)
    pv=win.pageview
    tv=pv.textview
    ext=extension(pv)
    assert ext and ext.model
def shot(dest):
    w=win.get_window()
    Gdk.pixbuf_get_from_window(w,0,0,w.get_width(),w.get_height()).savev(dest,'png',[],[])
def visible():
    b=tv.get_buffer()
    return b.get_text(*b.get_bounds(),False)
