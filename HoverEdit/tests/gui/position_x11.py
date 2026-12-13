"""Card placement before the delayed reference scan. Requires a private Xvfb."""
from edit_x11 import *
from x11_smoke import xt, flush
from gi.repository import GLib

put('Position', '====== Position ======\nFirst line\nAbove the link\n'
    '↳ [[Items#signal|Signal]]\nFollowing row\n'
    '↳ [[Noise Physics#shot-noise|Equation]]\nLast\n' + '\n'*42)


def run():
    shutil.copytree(os.environ['ZIMFOLD_SOURCE'], Path(g.PLUGIN_DST).parent/'zimfold')
    g.PluginManager.load_plugin('zimfold')
    ctx = g.Context()
    ctx.window.resize(970,850)
    ctx.window.open_page(ZPath('Position'))
    move(1500,930)
    process(520)
    v = ctx.session.inline
    b, tv = v.buf, v.tv
    sources = g.read('Items'),g.read('Noise Physics')
    cards = list(v.cards.values())
    def check(lines):
        for n,c in zip(lines,cards):
            it = b.get_iter_at_line(n)
            y,h = tv.get_line_yrange(it)
            want = tv.buffer_to_window_coords(Gtk.TextWindowType.TEXT,0,y+h-c.gap+5)[1]
            rect = c.get_allocation()
            assert c.get_mapped() and abs(rect.y-want)<=2, (n,want,rect.y,c.get_mapped())
            assert rect.y + rect.height <= tv.buffer_to_window_coords(Gtk.TextWindowType.TEXT,0,y+h)[1]+1
    def send(k):
        for down in (1,0):
            xt.XTestFakeKeyEvent(display,lib.XKeysymToKeycode(display,k),down,0)
        flush(65)
    tv.grab_focus()
    it = b.get_iter_at_line(2)
    it.forward_to_line_end()
    b.place_cursor(it)
    check([3,5])
    send(Gdk.KEY_Return)
    check([4,6])
    print('PASS  Enter on the preceding line moves both text and equation cards by the first check.')
    process(250)
    b.place_cursor(b.get_iter_at_line(4))
    send(Gdk.KEY_Return)
    check([5,7])
    send(Gdk.KEY_BackSpace)
    check([4,6])
    process(300)
    assert list(v.cards.values())==cards and list(v.cards)==[4,6]
    print('PASS  Enter directly before the marker and Backspace keep the same card widgets.')
    b.place_cursor(b.get_iter_at_line(1))
    with b.user_action:
        b.insert_at_cursor('A line which must wrap in this editor. '*10)
    process(250)
    check([4,6])
    ctx.host.undo()
    process(220)
    check([4,6])
    with b.user_action:
        b.insert_at_cursor('a\nb\nc\n')
    process(240)
    check([7,9])
    tv.get_vadjustment().set_value(78)
    process(310)
    check([7,9])
    tv.get_vadjustment().set_value(0)
    ctx.host.undo()
    process(300)
    check([4,6])
    print('PASS  Wrapping, multiline insertion, scrolling and undo align with the reserved gaps.')
    c = cards[0]
    c.begin_edit()
    process(170)
    d = c.draft
    append(d, ' Private.')
    tv.grab_focus()
    with b.user_action:
        b.place_cursor(b.get_iter_at_line(4))
        b.set_editmode([])
        b.insert_at_cursor('↳ ')
        b.insert_link_at_cursor('Another copy','Items#signal')
        b.set_editmode([])
        b.insert_at_cursor('\n')
    process(380)
    assert v.cards[5] is c and v.cards[4] is not c and c.draft is d and d.value().endswith(' Private.')
    assert sources==(g.read('Items'),g.read('Noise Physics'))
    print('PASS  Inserting a duplicate above an open draft leaves the original edit attached and unsaved.')
    cancel(c)
    marks = [x.anchor_mark for x in v.cards.values()]
    ctx.window.open_page(ZPath('Home'))
    process(300)
    assert all(m.get_deleted() for m in marks)
    print('PASS  A page switch releases every private location mark.')
    ctx.window.close()
    process(180)

if __name__ == '__main__':
    try: run()
    finally:
        lib.XCloseDisplay(display)
        shutil.rmtree(g.TMP,ignore_errors=True)
