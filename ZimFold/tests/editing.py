"""Integration with Zim's real text buffers and page storage."""
import harness as h
from harness import pump,visible,PagePath,pm,folder,root,Gtk
import shutil
from zim.gui.mainwindow import PageWindow
from zim.gui.preferencesdialog import PluginsTreeModel

def goto(name):
    h.win.open_page(PagePath(name))
    pump(260)
    return h.ext.model

def run():
    shutil.copyfile(folder/'Formatting.txt',folder/'Control.txt')
    shutil.copytree(folder/'Formatting',folder/'Control')
    h.launch()
    rows=[row for row in PluginsTreeModel(pm) if row[0]=='zimfold']
    assert len(rows)==1 and rows[0][2] and rows[0][3]=='ZimFold'
    print('PASS  Zim discovers exactly one activatable plugin')
    home=folder/'Home.txt'
    orig=home.read_bytes()
    m=h.ext.model
    b=m.buf
    m.collapse_all()
    assert len(m.marks)==8
    b.place_cursor(b.get_iter_at_line(18))
    pump()
    assert 'At 10,000 electrons' in visible()
    assert 'Measure the temporal' not in visible()
    print('PASS  Cursor navigation reveals only the required branches')
    m.collapse_all()
    b.select_range(b.get_iter_at_line(3),b.get_iter_at_line(26))
    assert 'At 10,000 electrons' in visible()
    assert 'Compare the saturation' not in visible()
    print('PASS  A selection spanning folded sections reveals them')
    b.place_cursor(b.get_start_iter())
    m.collapse_all()
    other=goto('Measurement Plan')
    assert len(other.items)==3 and not other.marks
    assert not m.marks and len(h.ext.plugin.models)==1
    m=goto('Home')
    assert len(m.marks)==8 and orig==home.read_bytes()
    m.expand_all()
    print('PASS  Page changes restore the fold state and leave the source untouched')
    m.toggle(11)
    b=m.buf
    with b.user_action:
        b.place_cursor(b.get_iter_at_line(3))
        b.insert_at_cursor('A line above\n')
    pump(250)
    assert 'Shot noise' not in visible().splitlines() and 12 in m.marks, m.marks
    h.pv.undo()
    pump(250)
    assert 11 in m.marks and 'A line above' not in visible()
    h.pv.redo()
    pump(250)
    assert 12 in m.marks
    m.expand_all()
    h.pv.undo()
    pump(250)
    assert 'A line above' not in visible()
    print('PASS  Edits above a folded section track line changes and preserve undo and redo')
    m=goto('Control')
    def edit(model):
        buf=model.buf
        with buf.user_action:
            buf.place_cursor(buf.get_iter_at_line_offset(2,2))
            buf.insert_at_cursor('EXTERNAL')
        pump(250)
        h.pv.save_changes()
        pump()
    edit(m)
    expected=(folder/'Control.txt').read_bytes().split(b'\n\n',1)[1]
    m=goto('Formatting')
    buf=m.buf
    original=buf.get_parsetree().tostring()
    widgets=h.tv.get_inserted_object_widgets()
    assert len(widgets)>=2
    m.toggle(4)
    pump()
    assert not any(w.get_mapped() for w in widgets)
    assert original==buf.get_parsetree().tostring() and not h.pv.page.modified
    edit(m)
    assert m.marks and 'nested bullet' not in visible()
    actual=(folder/'Formatting.txt').read_bytes().split(b'\n\n',1)[1]
    assert actual==expected and b'EXTERNAL' in actual
    m.expand_all()
    pump()
    assert all(w.get_mapped() for w in widgets)
    print('PASS  Identical saved body with and without folding, including table, image, formatting, lists and links')
    h.pv.set_readonly(True)
    m.toggle(4)
    assert m.marks and not h.pv.page.modified
    m.expand_all()
    h.pv.set_readonly(False)
    print('PASS  Read-only pages can fold and expand')
    m=goto('Home')
    m.toggle(11)
    w=PageWindow(h.nb,h.pv.page,h.win.navigation)
    Gtk.Window.show_all(w)
    pump()
    ext=h.extension(w.pageview)
    assert ext and ext.model is m and len(m.views)==2
    m.toggle(11)
    w.close()
    pump()
    assert len(m.views)==1,len(m.views)
    print('PASS  Two native windows share one folding model and release it on close')
    m.collapse_all()
    pump()
    pm.remove_plugin('zimfold')
    pump()
    assert 'At 10,000 electrons' in visible()
    assert not m.views and not m.marks and not m.hidden
    assert h.tv.get_border_window_size(Gtk.TextWindowType.LEFT)==0
    pm.load_plugin('zimfold')
    pump()
    assert h.extension(h.pv).model
    print('PASS  Disable restores all content and the gutter, re-enable works')
    h.win.close()
    pump()
    assert not h.dialogs,h.dialogs
if __name__=='__main__':run()
