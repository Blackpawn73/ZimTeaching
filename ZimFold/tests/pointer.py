"""X11 end-to-end test. Run only on an isolated Xvfb display."""
import os
if os.getenv('ZIMFOLD_ISOLATED_XVFB') != '1':
    raise SystemExit('Use a dedicated Xvfb display. See README.md.')
import ctypes as C
import harness as h
from harness import Gtk, Gdk, pump as process
lib = C.CDLL('libX11.so.6')
xt = C.CDLL('libXtst.so.6')
lib.XOpenDisplay.restype = C.c_void_p
display = C.c_void_p(lib.XOpenDisplay(None))
assert display
def flush(ms=60):
    lib.XSync(display, 0)
    process(ms)
def move(x, y, ms=50):
    scale=h.tv.get_scale_factor()
    xt.XTestFakeMotionEvent(display, -1, x*scale, y*scale, 0)
    flush(ms)
def click():
    for down in (1, 0):
        xt.XTestFakeButtonEvent(display, 1, down, 0)
    flush()
def key(k, *modifiers):
    for down, seq in [(1, modifiers+(k,)), (0, (k,)+modifiers[::-1])]:
        for v in seq:
            xt.XTestFakeKeyEvent(display, lib.XKeysymToKeycode(display, v), down, 0)
    flush(120)

ctrl,shift=Gdk.KEY_Control_L,Gdk.KEY_Shift_L
def arrow(title):
    return next(b for b in h.ext.pool if b.get_visible() and b.fold_key[0].title==title)

def press(title):
    b=arrow(title)
    _,x,y=b.get_window().get_origin()
    a=b.get_allocation()
    if not b.get_has_window():
        x+=a.x
        y+=a.y
    move(x+a.width//2,y+a.height//2)
    click()
    process(180)

def run():
    h.launch()
    m=h.ext.model
    tv=h.tv
    buf=m.buf
    home=h.folder/'Home.txt'
    disk=(home.read_bytes(),home.stat().st_mtime_ns)
    initial=buf.get_parsetree().tostring()
    press('Shot noise')
    assert 'Worked example' not in h.visible() and 'Read noise' in h.visible(),m.marks
    press('Noise sources')
    assert 'Shot noise' not in h.visible().splitlines()
    press('Noise sources')
    assert 'Shot noise' in h.visible().splitlines() and 'Worked example' not in h.visible()
    print('PASS  Pointer clicks and nested fold preservation')
    key(Gdk.KEY_F7,ctrl,shift)
    assert 'Noise sources' in h.visible() and 'Shot noise' not in h.visible().splitlines()
    assert len(m.marks)==8,len(m.marks)
    key(Gdk.KEY_F8,ctrl,shift)
    assert not m.marks and 'Worked example' in h.visible()
    print('PASS  Collapse all and expand all shortcuts preserve the title')
    buf.place_cursor(buf.get_iter_at_line(15))
    key(Gdk.KEY_space,ctrl,shift)
    assert 'Worked example' not in h.visible() and buf.get_insert_iter().get_line()==14
    key(Gdk.KEY_space,ctrl,shift)
    assert not m.marks
    assert (home.read_bytes(),home.stat().st_mtime_ns)==disk
    assert not buf.get_modified() and not h.pv.page.modified
    print('PASS  Keyboard toggle from section body and no notebook writes')
    buf.place_cursor(buf.get_iter_at_line(14))
    press('Shot noise')
    buf.place_cursor(buf.get_iter_at_line(22))
    key(Gdk.KEY_BackSpace)
    assert not m.marks and initial==buf.get_parsetree().tostring()
    press('Shot noise')
    i=buf.get_iter_at_line(14)
    i.forward_to_line_end()
    buf.place_cursor(i)
    key(Gdk.KEY_Delete)
    assert not m.marks and initial==buf.get_parsetree().tostring()
    print('PASS  Backspace and Delete at folded boundaries expand without deleting')
    press('Shot noise')
    key(Gdk.KEY_a,ctrl)
    assert not m.marks and buf.get_has_selection()
    buf.place_cursor(buf.get_start_iter())
    print('PASS  Select All reveals folded text')
    h.win.resize(740,450)
    process(350)
    a=tv.get_vadjustment()
    a.set_value(a.get_upper()-a.get_page_size())
    process(410)
    press('Lab notebook')
    assert 'quick outline' not in h.visible(),h.visible()[-120:]
    press('Lab notebook')
    assert 'quick outline' in h.visible()
    assert buf.get_parsetree().tostring()==initial
    print('PASS  Scroll and resize keep the last arrow aligned and clickable')
    path='<Actions>/ZimFoldPageViewExtension/zimfold_toggle'
    assert Gtk.AccelMap.lookup_entry(path)[0],path
    assert Gtk.AccelMap.change_entry(path,Gdk.KEY_y,Gdk.ModifierType.CONTROL_MASK,True)
    process(180)
    buf.place_cursor(buf.get_iter_at_line(31))
    key(Gdk.KEY_y,ctrl)
    assert 31 in m.marks
    key(Gdk.KEY_y,ctrl)
    assert not m.marks
    print('PASS  Reassigning the toggle shortcut through the GTK accelerator map')
    h.win.close()
    process(160)
    assert (home.read_bytes(),home.stat().st_mtime_ns)==disk
    assert not h.dialogs
    print('PASS  File contents and modification time unchanged after closing')
if __name__=='__main__':
    try: run()
    finally: lib.XCloseDisplay(display)
