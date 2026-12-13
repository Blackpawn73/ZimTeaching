"""Use XTest to navigate branches within HoverEdit 0.6 popovers."""
import sys
import pointer as p
from pointer import h,Gtk,Gdk,key,ctrl,shift,process
from popup import hover
from zoom_input import press,text_click

def arrow(f,title):
    return next(b for b in f.pool if b.get_mapped() and b.fold_key[0].title==title)

def run():
    path=h.folder/'Home.txt'
    path.write_text(path.read_text().replace('Click an arrow', '[[Lists]]   Click an arrow'))
    lists=h.folder/'Lists.txt'
    lists.write_text(lists.read_text().replace('* Sensor temperature','* Sensor temperature, see [[Measurement Plan]]'))
    before=path.read_bytes()
    h.launch()
    h.win.resize(1320,860)
    process(350)
    s=h.find_extension(h.pv,sys.modules['zim.plugins.hoveredit'].HoverEditPageViewExtension).session
    hover(h.tv,'Lists')
    f=s.editor.folds
    m=f.model
    press(arrow(f,'Camera setup'),True)
    assert m.zoom.root.line==4 and f.crumbs.bar.get_mapped()
    assert h.win.get_focus() is f.tv and not h.ext.model.zoom.root
    print('PASS  Ctrl+click focuses and isolates a branch inside a popup')
    m.buf.place_cursor(m.buf.get_iter_at_line(6))
    key(Gdk.KEY_F9,ctrl,shift)
    assert m.zoom.root.line==5 and not h.ext.model.zoom.root
    key(Gdk.KEY_F10,ctrl,shift)
    assert m.zoom.root.line==4
    key(Gdk.KEY_F11,ctrl,shift)
    assert not m.zoom.root and not h.ext.model.zoom.root
    print('PASS  Popup keyboard zoom, Up and Full page leave the main editor unchanged')
    text_click(f.tv,4,5)
    assert m.zoom.root.line==4
    hover(f.tv,'Measurement Plan')
    assert s.child.is_visible()
    c=s.child.editor.folds
    press(arrow(c,'Dark frames'),True)
    assert c.model.zoom.root.line==2 and m.zoom.root.line==4
    key(Gdk.KEY_Escape)
    assert s.is_visible() and not s.child.is_visible() and m.zoom.root.line==4
    print('PASS  Nested popups have separate paths and Esc returns to the parent branch')
    hover(f.tv,'Measurement Plan',True)
    assert s.editor.page.name=='Measurement Plan' and not s.editor.folds.model.zoom.root
    key(Gdk.KEY_Left,Gdk.KEY_Alt_L)
    assert s.editor.page.name=='Lists' and not s.editor.folds.model.zoom.root
    print('PASS  Ctrl+hover and Back clear temporary zoom when changing pages')
    f=s.editor.folds
    press(arrow(f,'Camera setup'),True)
    b=f.model.buf
    it=b.get_iter_at_line(6)
    it.forward_to_line_end()
    b.insert(it,' in seconds')
    process(330)
    assert f.model.zoom.root.line==4
    assert s.controller.request_close()
    process(280)
    assert lists.read_text().count('in seconds')==1 and 'Archive results' in lists.read_text()
    assert path.read_bytes()==before and len(h.ext.plugin.models)==1
    print('PASS  Closing a zoomed popup saves the edit and preserves text outside the branch')
    h.win.close()
    process()
    assert not h.dialogs
if __name__=='__main__':
    try: run()
    finally: p.lib.XCloseDisplay(p.display)
