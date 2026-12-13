"""Start with a persisted Ctrl+E equation binding and usual plugins preloaded."""
import gui_integration as g
from x11_smoke import key, lib, display
from gi.repository import Gtk, Gdk, GLib
from zim.config import ConfigManager
from pathlib import Path

def run():
    config=Path(ConfigManager.get_config_file('accelmap').file.path)
    assert Path(g.TMP) in config.parents
    config.parent.mkdir(parents=True,exist_ok=True)
    config.write_text('(gtk_accel_path "<Actions>/NotebookView/edit_object" "")\n'
                      '(gtk_accel_path "<Actions>/inserted_objects/insert_image+equation" "<Primary>e")\n')
    for plugin in ('pageindex','pathbar','tableeditor','toolbar','equationeditor','hoveredit'):
        g.PluginManager.load_plugin(plugin)
    c=g.Context()
    ctrl=Gdk.ModifierType.CONTROL_MASK
    baseline=g.snapshot(g.NB_DIR)
    s=g.nested(c,'Research','+Draft')
    tv=s.editor.pageview.textview
    tv.grab_focus()
    g.process(120)
    g.DIALOGS.clear()
    key(Gdk.KEY_e,Gdk.KEY_Control_L)
    assert g.DIALOGS==['ImageGeneratorDialog'],g.DIALOGS
    print('PASS  A pre-existing Ctrl+E equation binding opens the dialog on a nested draft')
    from zim.plugins.hoveredit import insertmenu,shortcuts
    m=insertmenu.build_menu(s.editor.pageview,lambda k:None)
    shortcuts.show_labels(m,s._get_bindings(s.editor.pageview))
    item=next(i for i in m.get_children() if getattr(i,'hoveredit_action','')=='object:image+equation')
    k,mods=item.get_child().get_accel()
    assert k==Gdk.KEY_e and mods==ctrl
    m.destroy()
    print('PASS  Popup Insert menu displays the configured equation shortcut')
    assert c.session.controller.request_close()
    g.process(120)
    assert baseline==g.snapshot(g.NB_DIR)
    assert c.window.get_focus() is c.host.textview
    print('PASS  Cancelling leaves the draft off disk')
    s=g.nested(c,'Research','+Energy')
    tv=s.editor.pageview.textview
    tv.grab_focus()
    g.process(120)
    seen=[]
    def respond():
        for dialog in Gtk.Window.list_toplevels():
            if type(dialog).__name__=='ImageGeneratorDialog' and dialog.get_mapped():
                seen.append(s.is_visible() and s._inserting)
                buf=dialog.textview.get_buffer()
                buf.set_text('E=mc^2')
                buf.set_modified(True)
                dialog.response(Gtk.ResponseType.OK)
                return False
        return True
    g.zim.gui.widgets.TEST_MODE=False
    try:
        GLib.timeout_add(260,respond)
        key(Gdk.KEY_e,Gdk.KEY_Control_L)
        g.process(300)
        assert seen==[True] and c.window.get_focus() is tv,seen
        key(Gdk.KEY_Escape,Gdk.KEY_Shift_L)
        assert 'equation.png' in g.read('Research:Energy')
        folder=Path(g.NB_DIR)/'Research'/'Energy'
        assert (folder/'equation.tex').read_text().strip()=='E=mc^2'
        assert (folder/'equation.png').read_bytes().startswith(b'\x89PNG')
        after=g.snapshot(g.NB_DIR)
        assert baseline['Home.txt']==after['Home.txt'] and baseline['Research.txt']==after['Research.txt']
        print('PASS  Visible equation dialog opened by Ctrl+E restores focus and writes only the nested target')
    finally:
        g.zim.gui.widgets.TEST_MODE=True
    g.DIALOGS.clear()
    key(Gdk.KEY_e,Gdk.KEY_Control_L)
    assert g.DIALOGS==['ImageGeneratorDialog'],g.DIALOGS
    print('PASS  Ctrl+E still reaches the main editor after closing the popups')
    c.window.close()
    g.process(150)

if __name__=='__main__':
    try:
        run()
    finally:
        lib.XCloseDisplay(display)
        g.shutil.rmtree(g.TMP,ignore_errors=True)
