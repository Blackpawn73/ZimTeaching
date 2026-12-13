"""Use Zim's real binding registry, GTK, XTest and equation generator in isolation."""
from nested_x11 import (Context, move, key, click, Gdk, process, hover, read,
                        lib, display, shutil, TMP, snapshot, NB_DIR, point)
from pathlib import Path
import gui_integration as g
from gi.repository import Gtk

CTRL = Gdk.ModifierType.CONTROL_MASK
EQ = '<Actions>/inserted_objects/insert_image+equation'
TABLE = '<Actions>/inserted_objects/insert_table'
STRONG = '<Actions>/NotebookView/apply_format_strong'

def bind(path,k,mods=CTRL):
    assert Gtk.AccelMap.change_entry(path,k,mods,True),path
    process(100)
    assert Gtk.AccelMap.lookup_entry(path)[1].accel_key==k

def send(k):
    key(k,Gdk.KEY_Control_L)

def enter(tv):
    move(*point(tv,tv.get_buffer().get_iter_at_line(0)))
    click()
    key(Gdk.KEY_End,Gdk.KEY_Control_L)
    assert tv.get_toplevel().get_focus() is tv

def run():
    g.PluginManager.load_plugin('tableeditor')
    g.PluginManager.load_plugin('equationeditor')
    c=Context()
    before=snapshot(NB_DIR)
    s=c.session
    hover(c.host.textview,'Research')
    hover(s.editor.pageview.textview,'+Image Sensors')
    child=s.child
    tv=child.editor.pageview.textview
    enter(tv)
    assert s._get_bindings(child.editor.pageview).by_key[(Gdk.KEY_e,int(CTRL))]=='edit_object'
    assert Gtk.AccelMap.lookup_entry(EQ)[1].accel_key==0
    print('PASS  Default Ctrl+E and the unassigned equation action are left intact')
    bind(EQ,Gdk.KEY_e)
    seen=[]
    def equation(dialog):
        seen.append(type(dialog).__name__)
        if seen[-1]=='ImageGeneratorDialog':
            buf=dialog.textview.get_buffer()
            buf.set_text('E=mc^2')
            buf.set_modified(True)
            assert dialog.do_response_ok() is not False
        dialog.destroy()
    g.zim.gui.widgets.TEST_MODE_RUN_CB=equation
    key(Gdk.KEY_Return)
    send(Gdk.KEY_e)
    g.zim.gui.widgets.TEST_MODE_RUN_CB=g.dialog_cb
    assert seen==['ImageGeneratorDialog'],seen
    assert c.window.get_focus() is tv
    send(Gdk.KEY_s)
    assert 'equation.png' in read('Research:Image Sensors')
    folder=Path(NB_DIR)/'Research'/'Image_Sensors'
    assert (folder/'equation.tex').read_text().strip()=='E=mc^2'
    assert (folder/'equation.png').read_bytes().startswith(b'\x89PNG')
    print('PASS  Ctrl+E inserts one rendered equation into the focused second-level page')
    bind(EQ,Gdk.KEY_j)
    g.DIALOGS.clear()
    send(Gdk.KEY_e)
    assert 'ImageGeneratorDialog' not in g.DIALOGS,g.DIALOGS
    g.DIALOGS.clear()
    send(Gdk.KEY_j)
    assert g.DIALOGS==['ImageGeneratorDialog'],g.DIALOGS
    bind(EQ,0,Gdk.ModifierType(0))
    send(Gdk.KEY_j)
    assert g.DIALOGS==['ImageGeneratorDialog'],g.DIALOGS
    print('PASS  Reassigning and clearing the equation shortcut takes effect in the open popup')
    bind(TABLE,Gdk.KEY_e)
    g.DIALOGS.clear()
    send(Gdk.KEY_e)
    assert g.DIALOGS==['EditTableDialog'],g.DIALOGS
    print('PASS  The same key follows Table Editor after reassignment')
    bind(STRONG,Gdk.KEY_y)
    key(Gdk.KEY_Return)
    send(Gdk.KEY_y)
    for k in 'bold':
        key(ord(k))
    send(Gdk.KEY_y)
    key(Gdk.KEY_Escape,Gdk.KEY_Shift_L)
    assert '**bold**' in read('Research:Image Sensors'),read('Research:Image Sensors')[-220:]
    after=snapshot(NB_DIR)
    assert before['Home.txt']==after['Home.txt'] and before['Research.txt']==after['Research.txt']
    print('PASS  Remapped main editor bold shortcut works, both ancestors are unchanged')
    c.prefs['enable_editing']=False
    move(30,120)
    hover(c.host.textview,'Research')
    enter(s.editor.pageview.textview)
    g.DIALOGS.clear()
    send(Gdk.KEY_e)
    assert not g.DIALOGS and not s.popup.detach_button.get_visible()
    key(Gdk.KEY_Escape)
    assert after==snapshot(NB_DIR)
    print('PASS  Read-only focus cannot insert objects or detach a writable editor')
    c.window.close()
    process(150)

if __name__=='__main__':
    try:
        run()
    finally:
        lib.XCloseDisplay(display)
        shutil.rmtree(TMP,ignore_errors=True)
