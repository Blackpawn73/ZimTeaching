"""X11 end-to-end test. Run only on an isolated Xvfb display."""
import os
if os.getenv('HOVEREDIT_ISOLATED_XVFB') != '1':
    raise SystemExit('Use a dedicated Xvfb display. See tests/gui/README.md.')
import ctypes as C
from gui_integration import Context, Gtk, Gdk, process, read, NB_DIR, snapshot, TMP, shutil
lib = C.CDLL('libX11.so.6')
xt = C.CDLL('libXtst.so.6')
lib.XOpenDisplay.restype = C.c_void_p
display = C.c_void_p(lib.XOpenDisplay(None))
assert display
def flush(ms=60):
    lib.XSync(display, 0)
    process(ms)
def move(x, y, ms=50):
    xt.XTestFakeMotionEvent(display, -1, x, y, 0)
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
def point(tv, it):
    r = tv.get_iter_location(it)
    t = Gtk.TextWindowType.TEXT
    x, y = tv.buffer_to_window_coords(t, r.x, r.y)
    _, wx, wy = tv.get_window(t).get_origin()
    return x+wx+2, y+wy+r.height//2
def link(tv, target):
    buf = tv.get_buffer()
    it = buf.get_start_iter()
    while not it.is_end():
        if (buf.get_link_data(it) or {}).get('href') == target:
            it.forward_chars(3)
            return point(tv, it)
        it.forward_char()
    raise AssertionError(target)
def text(buf):
    return buf.get_text(*buf.get_bounds(), True)
def run():
    ctx = Context()
    host = ctx.host.textview
    name = 'Research:Fano Noise'
    before = snapshot(NB_DIR)
    host_before = text(host.get_buffer())
    pos = link(host, ':' + name)
    move(*pos, 190)
    assert not ctx.visible()
    process(520)
    assert ctx.visible() and ctx.session.editor.page.name == name, ctx.session.controller.state
    assert ctx.window.get_focus() is host
    print('PASS  Pointer hover opens the intended page and keeps host focus')
    preview = ctx.preview.textview
    buf = preview.get_buffer()
    here = point(preview, buf.get_iter_at_line(2))
    move(*here, 710)
    assert ctx.visible()
    move(1300, 750, 790)
    assert not ctx.visible()
    assert before == snapshot(NB_DIR)
    print('PASS  Pointer transfer, dismissal and unchanged files')
    move(*pos, 730)
    assert ctx.visible(), 'second hover failed'
    preview = ctx.preview.textview
    buf = preview.get_buffer()
    move(*point(preview, buf.get_iter_at_line(2)))
    click()
    assert ctx.window.get_focus() is preview, ctx.window.get_focus()
    assert ctx.session.controller.state == 'EDITING'
    for k in 'xyz':
        key(ord(k))
    typed = text(buf)
    assert 'xyz' in typed and text(host.get_buffer()) == host_before, typed
    print('PASS  Click and keyboard input target the linked page')
    move(1300, 750, 700)
    assert ctx.visible()
    key(Gdk.KEY_z, Gdk.KEY_Control_L)
    assert text(buf) != typed and text(host.get_buffer()) == host_before, 'undo'
    key(Gdk.KEY_z, Gdk.KEY_Control_L, Gdk.KEY_Shift_L)
    assert text(buf) == typed, 'redo'
    print('PASS  Pointer departure while editing, undo and redo')
    key(Gdk.KEY_s, Gdk.KEY_Control_L)
    assert 'xyz' in read(name), 'Ctrl+S did not save'
    key(Gdk.KEY_Escape)
    assert not ctx.visible() and ctx.window.get_focus() is host
    assert 'xyz' in read(name) and text(host.get_buffer()) == host_before
    print('PASS  Ctrl+S, Escape and host focus restoration')
    move(*pos, 750)
    assert ctx.visible() and 'xyz' in text(ctx.preview.textview.get_buffer())
    click()
    assert ctx.window.page.name == name and not ctx.visible(), ctx.window.page.name
    print('PASS  Reopen and ordinary link navigation')
    ctx.window.close()
    process(150)
if __name__ == '__main__':
    try:
        run()
    finally:
        lib.XCloseDisplay(display)
        shutil.rmtree(TMP, ignore_errors=True)
