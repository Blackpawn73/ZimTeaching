"""Use real pointer and keyboard events on an isolated Xvfb display."""
from nested_x11 import (Context, move, key, click, Gdk, process, hover, read,
                        lib, display, shutil, TMP, snapshot, NB_DIR)

def run():
    ctx = Context()
    host = ctx.host.textview
    s = ctx.session
    name = 'Research:Dark Current'
    before = snapshot(NB_DIR)
    hover(host, name)
    assert s._draft and ctx.window.get_focus() is host
    move(1300, 750, 1050)
    assert not ctx.visible() and before == snapshot(NB_DIR)
    print('PASS  Pointer hover opens a new template and moving away writes no file')
    hover(host, name)
    assert s._draft
    btn = s.popup.insert_button
    x, y = btn.translate_coordinates(ctx.window, 0, 0)
    _, wx, wy = ctx.window.get_window().get_origin()
    move(x+wx+10, y+wy+9)
    click()
    process(200)
    menu = s._insert_menu
    assert menu and menu.get_mapped()
    item = next(i for i in menu.get_children()
                if getattr(i,'hoveredit_action',None)=='insert_checkbox_list')
    key(Gdk.KEY_Home)
    for _ in menu.get_children():
        if menu.get_selected_item() == item:
            break
        key(Gdk.KEY_Down)
    assert menu.get_selected_item() == item
    key(Gdk.KEY_Return)
    assert ctx.visible() and not menu.get_mapped()
    assert ctx.window.get_focus() is s.editor.pageview.textview
    print('PASS  Clicking Insert and choosing a checkbox returns focus to the draft')
    for ch in 'probe':
        key(ord(ch))
    key(Gdk.KEY_Escape)
    assert not ctx.visible()
    assert '[ ] probe' in read(name),read(name)
    assert before['Home.txt'] == snapshot(NB_DIR)['Home.txt']
    print('PASS  Typing and Esc save the new checklist on the linked page only')
    ctx.window.close()
    process(160)

if __name__ == '__main__':
    try:
        run()
    finally:
        lib.XCloseDisplay(display)
        shutil.rmtree(TMP, ignore_errors=True)
