"""XTest regression checks for 0.5.1. Requires HoverEdit 0.6."""
import sys
import pointer as p
from pointer import h,Gtk,Gdk,key,ctrl,shift,process,move,click
from popup import hover


def type_at_end(m, crumbs, line, root):
    b = m.buf
    it = b.get_iter_at_line(line)
    if not it.ends_line():
        it.forward_to_line_end()
    b.place_cursor(it)
    key(Gdk.KEY_Return)
    process(260)
    for k in 'abc':
        key(ord(k))
    process(310)
    assert m.zoom.root and m.zoom.root.line == root, m.zoom.root
    assert crumbs.bar.get_mapped()
    assert 'abc' in b.get_text(*b.get_bounds(), False)


def run():
    path = h.folder / 'Home.txt'
    path.write_text(path.read_text().replace('Click an arrow', '[[Lists]]   Click an arrow'))
    (h.folder / 'Long.txt').write_text('Content-Type: text/x-zim-wiki\nWiki-Format: zim 0.6\n\n'
        '====== Long ======\n' + 'Before\n'*200 + '===== Middle =====\n' +
        'Inside the branch\n'*170 + '===== Next =====\nAfter\n')
    h.launch()
    h.win.resize(1300,850)
    process(340)
    m = h.ext.model
    m.zoom.focus(14)
    type_at_end(m, h.ext.crumbs, 21, 14)
    assert 'Read noise' not in h.visible()
    h.pv.save_changes()
    process(300)
    assert m.zoom.root.line == 14 and 'Read noise' in path.read_text()
    print('PASS  At a heading boundary, Enter, typing and saving preserve zoom and the next section')
    m.zoom.exit()
    h.win.open_page(h.PagePath('Lists'))
    process(340)
    m = h.ext.model
    b = m.buf
    b.place_cursor(b.get_iter_at_line(5))
    h.tv.grab_focus()
    key(Gdk.KEY_Right,ctrl)
    assert m.zoom.root and m.zoom.root.line == 5, m.zoom.root
    key(Gdk.KEY_Left,ctrl)
    assert m.zoom.root.line == 4
    print('PASS  Ctrl+Right enters the branch and Ctrl+Left moves to its parent')
    m.zoom.exit()
    b.place_cursor(b.get_iter_at_line_offset(5,2))
    key(Gdk.KEY_Right,ctrl,shift)
    assert not m.zoom.root and b.get_has_selection()
    b.place_cursor(b.get_iter_at_line_offset(5,2))
    h.ext.plugin.preferences['ctrl_arrows'] = False
    key(Gdk.KEY_Right,ctrl)
    assert not m.zoom.root and b.get_insert_iter().get_line_offset() > 2
    h.ext.plugin.preferences['ctrl_arrows'] = True
    b.place_cursor(b.get_iter_at_line_offset(1,3))
    key(Gdk.KEY_Right,ctrl)
    assert not m.zoom.root and b.get_insert_iter().get_line_offset() > 3
    print('PASS  Word selection, shortcut opt-out and ordinary text navigation still work')
    m.zoom.focus(5)
    process(300)
    last = b.get_iter_at_line(7)
    last.forward_to_line_end()
    window = Gtk.TextWindowType.TEXT
    r = h.tv.get_iter_location(last)
    x,y = h.tv.buffer_to_window_coords(window,r.x,r.y)
    _,ox,oy = h.tv.get_window(window).get_origin()
    move(ox+x+24,oy+y+r.height+90)
    click()
    process(270)
    assert m.zoom.root and b.get_insert_iter().equal(last)
    key(Gdk.KEY_Down)
    key(Gdk.KEY_Right)
    assert m.zoom.root and b.get_insert_iter().equal(last)
    print('PASS  Clicking below the last row and pressing Down or Right stays in the branch')
    type_at_end(m, h.ext.crumbs, 7, 5)
    assert 'Sensor temperature' not in h.visible()
    h.pv.save_changes()
    process(310)
    assert m.zoom.root.line == 5 and 'Sensor temperature' in (h.folder/'Lists.txt').read_text()
    print('PASS  Appending a bullet keeps the breadcrumb and preserves the following sibling')
    h.win.open_page(h.PagePath('Long'))
    process(320)
    m = h.ext.model
    b = m.buf
    m.zoom.focus(201)
    process(360)
    it = b.get_iter_at_line_offset(287,4)
    b.place_cursor(it)
    h.tv.scroll_to_iter(it,.15,True,0.0,.45)
    process(490)
    pos = h.tv.get_visible_rect().y
    assert pos > 0
    for char in 'hello':
        key(ord(char))
        process(160)
    h.pv.save_changes()
    process(400)
    rect = h.tv.get_visible_rect()
    caret = h.tv.get_iter_location(b.get_insert_iter())
    assert rect.y <= caret.y < rect.y + rect.height
    assert abs(pos-rect.y) <= caret.height, (pos,rect.y)
    assert m.zoom.root.line == 201 and h.ext.crumbs.bar.get_mapped()
    print('PASS  Editing and saving in a long branch keeps the caret in view without scrolling away')
    h.win.open_page(h.PagePath('Home'))
    process(380)
    s = h.find_extension(h.pv,sys.modules['zim.plugins.hoveredit'].HoverEditPageViewExtension).session
    hover(h.tv,'Lists')
    f = s.editor.folds
    assert any(btn.get_mapped() for btn in f.pool)
    s.controller.popup_activated()
    f.tv.grab_focus()
    m = f.model
    m.buf.place_cursor(m.buf.get_iter_at_line(5))
    key(Gdk.KEY_Right,ctrl)
    assert m.zoom.root and m.zoom.root.line == 5 and not h.ext.model.zoom.root
    key(Gdk.KEY_Left,ctrl)
    assert m.zoom.root.line == 4
    print('PASS  HoverEdit 0.6.0 shows arrows and handles Ctrl+arrows locally')
    type_at_end(m, f.crumbs, 9, 4)
    assert s.controller.request_close()
    process(320)
    data = (h.folder/'Lists.txt').read_text()
    assert data.count('abc') == 2 and 'Acquisition' in data
    print('PASS  Appending in a zoomed popup retains its breadcrumb and saves both edits')
    h.win.close()
    process()
    assert not h.dialogs


if __name__ == '__main__':
    try: run()
    finally: p.lib.XCloseDisplay(p.display)
