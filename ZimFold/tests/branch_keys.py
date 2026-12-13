"""XTest with Line Sorter and HoverEdit. Requires an isolated display."""
import sys
import pointer as p
from pointer import h,Gdk,key,ctrl,shift,process
from popup import hover
from zim.gui.pageview.serialize import textbuffer_internal_serialize_range as serialize
alt = Gdk.KEY_Alt_L


def exercise(f, label):
    b=f.model.buf
    m=f.model
    f.tv.grab_focus()
    process(160)
    before=serialize(b,*b.get_bounds())
    def row(n):
        return b.get_text(*b.get_line_bounds(n),True).strip()
    def goto(n):
        b.place_cursor(b.get_iter_at_line_offset(n,4))
    goto(5)
    m.toggle(5)
    key(Gdk.KEY_Up,ctrl)
    assert row(4)=='A. Mathematics' and row(7)=='B. General Notes'
    assert set(m.marks)=={4} and b.get_insert_iter().get_line()==4
    assert row(6)=='2. Calculus'
    print('PASS ',label,'Ctrl+Up moves a folded alphabetic parent with Line Sorter enabled')
    key(Gdk.KEY_z,ctrl)
    assert serialize(b,*b.get_bounds())==before and set(m.marks)=={5}
    key(Gdk.KEY_Up,alt,shift)
    assert row(4)=='A. Mathematics' and set(m.marks)=={4}
    key(Gdk.KEY_Down,alt,shift)
    assert set(m.marks)=={5} and serialize(b,*b.get_bounds())==before
    print('PASS ',label,'Ctrl+Z and Alt+Shift vertical commands preserve the folded subtree')
    key(Gdk.KEY_Right,alt,shift)
    assert row(5)=='1. Mathematics' and row(8)=='B. Physics' and b.get_indent(6)==2
    key(Gdk.KEY_Left,alt,shift)
    assert serialize(b,*b.get_bounds())==before
    print('PASS ',label,'indent and outdent return identical formatted content')
    m.expand_all()
    goto(6)
    key(Gdk.KEY_Down,ctrl)
    assert row(6)=='1. Calculus' and row(7)=='2. Algebra'
    key(Gdk.KEY_z,ctrl)
    assert serialize(b,*b.get_bounds())==before
    goto(17)
    key(Gdk.KEY_Down,ctrl)
    assert row(17)=='a. Acquire flat fields' and row(18)=='b. Acquire dark frames'
    key(Gdk.KEY_z,ctrl)
    assert serialize(b,*b.get_bounds())==before
    print('PASS ',label,'Ctrl+Down moves numeric and lowercase items, with single-step Undo')


def run():
    h.pm.load_plugin('linesorter')
    path=h.folder/'Home.txt'
    path.write_text(path.read_text().replace('Click an arrow','[[Branches]] Click an arrow'))
    source=path.read_bytes()
    h.launch()
    h.win.resize(1270,830)
    process(400)
    hover(h.tv,'Branches')
    s=h.find_extension(h.pv,sys.modules['zim.plugins.hoveredit'].HoverEditPageViewExtension).session
    s.controller.popup_activated()
    pop=s.editor.folds
    exercise(pop,'Popup')
    assert s.controller.request_close()
    process(380)
    assert source==path.read_bytes() and not h.pv.page.modified
    print('PASS  Popup commands leave the source file unchanged')
    h.win.open_page(h.PagePath('Branches'))
    process(410)
    exercise(h.ext,'Main editor')
    h.ext.plugin.preferences['move_lists']=False
    h.ext.model.buf.place_cursor(h.ext.model.buf.get_iter_at_line_offset(6,5))
    assert not h.ext._list_keys(h.tv, type('Event',(),{'keyval':Gdk.KEY_Up,'state':Gdk.ModifierType.CONTROL_MASK})())
    h.ext.plugin.preferences['move_lists']=True
    key(Gdk.KEY_Left,alt)
    assert h.win.page.name=='Home',h.win.page.name
    key(Gdk.KEY_Right,alt)
    assert h.win.page.name=='Branches'
    print('PASS  Ctrl movement opt-out and native Alt history navigation remain available')
    h.win.close()
    process()
    assert not h.dialogs

if __name__=='__main__':
    try:run()
    finally:p.lib.XCloseDisplay(p.display)
