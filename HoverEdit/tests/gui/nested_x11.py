"""Pointer and keyboard tests on a dedicated Xvfb server only."""
from x11_smoke import (Context, move, key, click, Gdk, process, point, link,
                       text, read, lib, display, shutil, TMP, snapshot, NB_DIR)
import sys

def hover(tv, name):
    buf = tv.get_buffer()
    it = buf.get_start_iter()
    while not it.is_end() and (buf.get_link_data(it) or {}).get('href') != name:
        it.forward_char()
    assert not it.is_end(), name
    tv.scroll_to_iter(it, 0.1, False, 0, 0)
    process(260)
    x,y = link(tv, name)
    move(x, y, 35)
    move(x+1,y,725)

def append(tv, word):
    buf = tv.get_buffer()
    move(*point(tv, buf.get_iter_at_line(0)))
    click()
    assert tv.get_toplevel().get_focus() is tv
    key(Gdk.KEY_End, Gdk.KEY_Control_L)
    key(Gdk.KEY_Return)
    for k in word:
        key(ord(k))
    assert word in text(buf), text(buf)[-80:]

def run():
    ctx = Context()
    if '--compact' in sys.argv:
        ctx.window.resize(860,650)
        process(350)
    s = ctx.session
    main = ctx.host.textview
    orig = snapshot(NB_DIR)
    node = s
    for level, name in enumerate(('Research','+Image Sensors','Fano Noise','Photon Detection'),1):
        hover(node.host.textview,name)
        assert node.is_visible() and node.editor.page, ('missing', name)
        assert ctx.window.get_focus() is main
        assert len(list(s.visible_levels()))==level
        node = node.child
    print('PASS  Four nested link hovers, host focus retained')
    for count in (3,2,1,0):
        key(Gdk.KEY_Escape)
        assert len(list(s.visible_levels()))==count, count
    assert orig == snapshot(NB_DIR)
    print('PASS  Escape one level at a time, notebook unchanged')
    move(40,100)
    hover(main, 'Research')
    assert s.is_visible()
    parent = s.editor.pageview.textview
    append(parent,'prnt')
    hover(parent, '+Image Sensors')
    child = s.child
    assert child.is_visible()
    second = child.editor.pageview.textview
    append(second,'chld')
    key(Gdk.KEY_z, Gdk.KEY_Control_L)
    assert 'chld' not in text(second.get_buffer())
    assert 'prnt' in text(parent.get_buffer())
    key(Gdk.KEY_z, Gdk.KEY_Control_L,Gdk.KEY_Shift_L)
    assert 'chld' in text(second.get_buffer())
    print('PASS  Parent and child edits, isolated undo and redo')
    key(Gdk.KEY_Escape)
    assert s.is_visible() and not child.is_visible()
    assert ctx.window.get_focus() is parent
    assert 'chld' in read('Research:Image Sensors')
    print('PASS  Child saved and focus returned to parent')
    move(30,120)
    hover(parent,'+Fano Noise')
    assert child.is_visible() and child.editor.page.name == 'Research:Fano Noise'
    append(child.editor.pageview.textview, 'scnd')
    key(Gdk.KEY_Escape, Gdk.KEY_Shift_L)
    assert not child.is_visible() and not s.is_visible()
    assert 'scnd' in read('Research:Fano Noise')
    assert 'prnt' in read('Research')
    assert ctx.window.get_focus() is main
    assert orig['Home.txt'] == snapshot(NB_DIR)['Home.txt']
    print('PASS  Shift+Escape closes and saves the chain, Home untouched')
    if '--compact' not in sys.argv:
        move(35,110)
        hover(main,'Research')
        hover(parent,'+Image Sensors')
        move(*point(second,second.get_buffer().get_iter_at_line(0)),810)
        assert s.is_visible() and child.is_visible()
        move(*point(parent,parent.get_buffer().get_iter_at_line(0)),830)
        assert s.is_visible() and not child.is_visible()
        print('PASS  Pointer returns to parent and dismisses child only')
        hover(parent,'+Image Sensors')
        button = child.popup.pin_button
        def press_pin():
            x, y = button.translate_coordinates(ctx.window,0,0)
            _, wx, wy = ctx.window.get_window().get_origin()
            move(x+wx+10,y+wy+9)
            click()
        press_pin()
        move(1370,860,1250)
        click()
        assert child.pinned and child.is_visible() and s.is_visible()
        press_pin()
        move(1370,860,1550)
        assert not child.is_visible() and not s.is_visible()
        print('PASS  Pinned child stays across host click, unpin restores dismissal')
    ctx.window.close()
    process(100)
if __name__ == '__main__':
    try:
        run()
    finally:
        lib.XCloseDisplay(display)
        shutil.rmtree(TMP, ignore_errors=True)
