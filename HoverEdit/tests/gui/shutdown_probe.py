import os,sys,traceback,shutil,gc

import gui_integration as g
from gi.repository import GLib, Gtk
from zim.notebook import Notebook,Path
from zim.newfs import LocalFolder
from zim.gui.mainwindow import MainWindow
seen=[]
def report(*a):
    print("First diagnostic", a[2]) if not seen else None
    seen.append(a)
GLib.log_set_handler('Gtk', GLib.LogLevelFlags.LEVEL_CRITICAL,report)
for name in sys.argv[1:]: g.PluginManager.load_plugin(name)
print("Plugins", ", ".join(sorted(g.PluginManager.keys())) or "(none)")
nb=Notebook.new_from_dir(LocalFolder(g.NB_DIR))
nb.index.check_and_update()
w=MainWindow(nb,page=Path('Home'))
w.init_uistate()
Gtk.Window.show_all(w)
Gtk.Window.present(w)
g.process(450)
print('opening',len(seen))
w.close()
print('closing',len(seen))
g.process(180)
gc.collect()
print("After event loop",len(seen))
shutil.rmtree(g.TMP, ignore_errors=True)
