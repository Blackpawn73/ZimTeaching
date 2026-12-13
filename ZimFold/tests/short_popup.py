"""Visual regression for an outline shorter than a HoverEdit viewport."""
import os
import sys
import pointer as p
from pointer import h, Gtk, Gdk, key, ctrl, process, move
from popup import hover
from zoom_input import press, text_click
from zoom_popup import arrow


def pixels(tv, height):
    win = tv.get_window(Gtk.TextWindowType.TEXT)
    # Skip the first few pixels so the blinking caret cannot affect the test.
    pix = Gdk.pixbuf_get_from_window(win, 20, 0, min(475, win.get_width()-20), height)
    return bytes(pix.get_pixels())


def run():
    header = 'Content-Type: text/x-zim-wiki\nWiki-Format: zim 0.6\n\n'
    date = 'Created Saturday 12 December 2026\n\n'
    home = h.folder/'Home.txt'
    linked = h.folder/'Mathematics.txt'
    home.write_text(header+'====== Home ======\n'+date+
                    'A. [[General Notes]]\nB. [[Mathematics]]\nC. [[Physics]]\n')
    linked.write_text(header+'====== Mathematics ======\n'+date+
                      '* h\n\t* giver\n\t* taker\n\t* maker\n\t* \n* done\n\t* two\n\t* \n')
    (h.folder/'Nested.txt').write_text(header+'====== Nested ======\n'+date+
        '* Parent\n\t* Earlier\n\t* Child\n\t\t* Leaf\n* Next\n')
    files = home.read_bytes(), linked.read_bytes()
    h.launch()
    h.win.resize(1270, 850)
    process(340)
    s = h.find_extension(h.pv, sys.modules['zim.plugins.hoveredit'].HoverEditPageViewExtension).session
    hover(h.tv, 'Mathematics')
    s.controller.popup_activated()
    f = s.editor.folds
    tv, m, bar = f.tv, f.model, f.crumbs
    tv.grab_focus()
    b = m.buf
    s.popup.vbox.set_size_request(760, 620)
    css = Gtk.CssProvider()
    css.load_from_data(b'textview {font-family: monospace; font-size: 17pt;}')
    tv.get_style_context().add_provider(css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
    maker = b.get_iter_at_line(6)
    maker.forward_to_line_end()
    b.place_cursor(maker)
    process(480)
    adj = tv.get_vadjustment()
    assert adj.get_upper() == adj.get_page_size()
    height = tv.get_line_yrange(b.get_iter_at_line(3))[0]
    original = pixels(tv, height)
    assert height > 30 and len(set(original)) > 12

    def verify():
        process(360)
        assert not m.zoom.root and not bar.bar.get_mapped()
        assert b.get_insert_iter().is_start() and not b.get_start_iter().has_tag(m.tag)
        assert adj.get_value() == 0
        y = tv.get_visible_rect().y
        assert y == 0, ('stale viewport', y, 'height above first bullet', height)
        assert tv.get_line_at_y(y)[0].get_line() == 0
        assert arrow(f, 'Mathematics') and arrow(f, 'h') and arrow(f, 'done')
        assert pixels(tv, height) == original, 'Heading or date did not render at its original position'

    press(arrow(f, 'h'), True)
    assert m.zoom.root.line == 3 and not b.get_iter_at_line(3).has_tag(m.tag)
    assert 'done' not in b.get_text(*b.get_bounds(), False)
    assert bar.current.get_text() == 'h'
    press(bar.full)
    process(350)
    if os.environ.get('ZIMFOLD_CAPTURE'):
        win = s.popup.popover.get_window()
        Gdk.pixbuf_get_from_window(win,0,0,win.get_width(),win.get_height()).savev(
            os.environ['ZIMFOLD_CAPTURE'], 'png', [], [])
    verify()
    print('PASS  Full page restores heading and date pixels plus all three arrows on a short popup')
    text_click(tv, 3, 2)
    assert m.zoom.root.line == 3
    press(bar.links[0])
    verify()
    print('PASS  The Mathematics breadcrumb independently restores the full viewport')
    b.place_cursor(b.get_iter_at_line(6))
    key(Gdk.KEY_Right, ctrl)
    assert m.zoom.root.line == 3
    key(Gdk.KEY_Left, ctrl)
    verify()
    print('PASS  Ctrl+Right and Ctrl+Left restore a page with blank child bullets')
    press(arrow(f,'done'), True)
    assert m.zoom.root.line == 8
    key(Gdk.KEY_Home, ctrl)
    verify()
    print('PASS  Ctrl+Home restores the same pixels after zooming to the second branch')
    m.toggle(8)
    process(240)
    press(arrow(f, 'h'), True)
    press(bar.full)
    verify()
    assert set(m.marks) == {8} and 'two' not in b.get_text(*b.get_bounds(), False)
    m.expand_all()
    process(250)
    print('PASS  A separately saved fold remains closed when the page returns')
    assert s.controller.request_close()
    process(270)
    assert (home.read_bytes(),linked.read_bytes()) == files
    assert not h.ext.model.zoom.root and not h.dialogs
    print('PASS  Repeated returns preserve both notebook files and the main editor')
    h.win.open_page(h.PagePath('Mathematics'))
    process(460)
    main = h.ext
    first = pixels(h.tv, h.tv.get_line_yrange(main.model.buf.get_iter_at_line(3))[0])
    press(arrow(main, 'h'), True)
    press(main.crumbs.full)
    process(350)
    assert h.tv.get_visible_rect().y == 0
    assert pixels(h.tv, h.tv.get_line_yrange(main.model.buf.get_iter_at_line(3))[0]) == first
    print('PASS  A short main editor page restores its title and date pixels too')
    h.win.open_page(h.PagePath('Nested'))
    process(420)
    press(arrow(main, 'Parent'), True)
    move(900, 470, 230)  # Keep the tooltip outside the sampled rectangle.
    parent = pixels(h.tv, 92)
    press(arrow(main, 'Child'), True)
    assert main.model.zoom.root.line == 5
    press(main.crumbs.up)
    move(900, 470, 230)
    process(320)
    assert main.model.zoom.root.line == 3
    assert h.tv.get_visible_rect().y == 0
    assert pixels(h.tv, 92) == parent
    print('PASS  Up to an intermediate parent restores the lines above the child')
    h.win.close()
    process()


if __name__ == '__main__':
    try: run()
    finally: p.lib.XCloseDisplay(p.display)
