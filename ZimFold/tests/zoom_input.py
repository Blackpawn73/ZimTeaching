"""XTest checks on an isolated X server."""
import pointer as p
from pointer import h,Gtk,Gdk,move,click,key,ctrl,shift,process


def hold(active):
    p.xt.XTestFakeKeyEvent(p.display,p.lib.XKeysymToKeycode(p.display,ctrl),int(active),0)
    p.flush(55)

def press(widget, control=False):
    a=widget.get_allocation()
    _,x,y=widget.get_window().get_origin()
    if not widget.get_has_window():
        x+=a.x
        y+=a.y
    move(x+a.width//2,y+a.height//2)
    if control: hold(True)
    try: click()
    finally:
        if control: hold(False)
    process(230)

def text_click(tv,line,offset):
    it=tv.get_buffer().get_iter_at_line_offset(line,offset)
    tv.scroll_to_iter(it,.05,False,0,0)
    process(230)
    r=tv.get_iter_location(it)
    t=Gtk.TextWindowType.TEXT
    x,y=tv.buffer_to_window_coords(t,r.x,r.y)
    _,ox,oy=tv.get_window(t).get_origin()
    move(ox+x+1,oy+y+r.height//2)
    hold(True)
    try: click()
    finally: hold(False)
    process(240)

def run():
    h.launch()
    h.win.open_page(h.PagePath('Lists'))
    process(370)
    m=h.ext.model
    c=h.ext.crumbs
    b=m.buf
    f=h.folder/'Lists.txt'
    orig=(f.read_bytes(),f.stat().st_mtime_ns)
    tree=b.get_parsetree().tostring()
    press(p.arrow('Camera setup'),True)
    assert m.zoom.root and m.zoom.root.line==4,(m.zoom.root,m.marks)
    assert c.bar.get_mapped() and 'Acquisition' not in h.visible()
    assert c.current.get_text()=='Camera setup' and 'Illumination' in h.visible()
    print('PASS  Ctrl+clicking a blue arrow isolates a bullet subtree and shows breadcrumbs')
    text_click(h.tv,5,4)
    assert m.zoom.root.line==5 and 'Camera setup' not in h.visible()
    assert list(c.links)==[0,3,4],list(c.links)
    assert 'Keep the source' in h.visible() and 'Sensor temperature' not in h.visible()
    print('PASS  Ctrl+click on parent text zooms deeper and the path includes all ancestors')
    press(c.back)
    assert m.zoom.root.line==4
    press(c.forward)
    assert m.zoom.root.line==5
    press(c.links[3])
    assert m.zoom.root.line==3 and 'Review plots' in h.visible()
    press(c.up)
    # The all-enclosing H1 now returns directly to the full page.
    assert not m.zoom.root and not c.bar.get_visible()
    print('PASS  Back, Forward, ancestor jump, Up and Full page restore the requested scope')
    text_click(h.tv,14,4)
    assert m.zoom.root.line==14
    press(p.arrow('Measure noise'))
    assert set(m.marks)=={17}
    press(p.arrow('Measure noise'),True)
    assert m.zoom.root.line==17 and 'Calculate the RMS' in h.visible()
    press(c.full)
    assert set(m.marks)=={17} and 'Calculate the RMS' not in h.visible()
    print('PASS  A folded checkbox branch opens temporarily, then returns to its saved fold')
    m.expand_all()
    b.place_cursor(b.get_iter_at_line(7))
    key(Gdk.KEY_F9,ctrl,shift)
    assert m.zoom.root and m.zoom.root.line==5
    key(Gdk.KEY_F10,ctrl,shift)
    assert m.zoom.root and m.zoom.root.line==4
    key(Gdk.KEY_F11,ctrl,shift)
    assert not m.zoom.root
    print('PASS  Three main editor shortcuts control zoom, parent and full page')
    m.zoom.focus(5)
    process()
    key(Gdk.KEY_BackSpace)
    assert not m.zoom.root and tree==b.get_parsetree().tostring()
    m.zoom.focus(5)
    it=b.get_iter_at_line(7)
    it.forward_to_line_end()
    b.place_cursor(it)
    key(Gdk.KEY_Delete)
    assert not m.zoom.root and tree==b.get_parsetree().tostring()
    print('PASS  Backspace and Delete at hidden boundaries reveal the page without deleting')
    m.zoom.focus(5)
    process()
    key(Gdk.KEY_a,ctrl)
    assert not m.zoom.root and b.get_has_selection()
    b.place_cursor(b.get_start_iter())
    print('PASS  Select All restores full context before a bulk edit')
    h.win.resize(580,510)
    m.zoom.focus(5)
    process(440)
    assert c.overflow and c.overflow.get_mapped()
    assert c.overflow.get_popup().get_children()[0].get_label()=='Detector experiments'
    c.overflow.get_popup().get_children()[1].activate()
    process()
    assert m.zoom.root.line==3
    press(c.full)
    assert not m.zoom.root
    print('PASS  Narrow editor exposes earlier ancestors in the overflow menu')
    assert tree==b.get_parsetree().tostring()
    assert not h.pv.page.modified
    h.win.close()
    process()
    assert (f.read_bytes(),f.stat().st_mtime_ns)==orig
    print('PASS  Zoom, folding and breadcrumb navigation leave notebook bytes and timestamp unchanged')

if __name__=='__main__':
    try: run()
    finally: p.lib.XCloseDisplay(p.display)
