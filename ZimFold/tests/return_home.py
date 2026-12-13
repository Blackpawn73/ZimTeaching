"""Real GTK navigation checks on a multi-screen page and in HoverEdit."""
import sys
import pointer as p
from pointer import h, Gtk, Gdk, process, key, ctrl, shift
from zoom_input import press
from popup import hover


def enter(f):
    m = f.model
    f.tv.grab_focus()
    m.zoom.focus(122)
    process(190)
    m.buf.place_cursor(m.buf.get_iter_at_line(123))
    key(Gdk.KEY_Right, ctrl)
    process(200)
    assert m.zoom.root.line == 123 and f.crumbs.bar.get_mapped()
    assert m.buf.get_start_iter().has_tag(m.tag)


def at_top(f):
    process(380)
    m = f.model
    assert not m.zoom.root and not m.zoom.history and not f.crumbs.bar.get_mapped()
    assert m.buf.get_insert_iter().is_start()
    assert not m.buf.get_start_iter().has_tag(m.tag)
    assert f.tv.get_line_yrange(m.buf.get_start_iter())[1] > 0
    assert f.tv.get_visible_rect().y == 0, f.tv.get_visible_rect().y
    assert 'Last section' in m.buf.get_text(*m.buf.get_bounds(), False)


def run():
    page = ('Content-Type: text/x-zim-wiki\nWiki-Format: zim 0.6\n\n====== Home ======\n'
        + '[[Long]]\n' + 'Some earlier text\n'*119 + '===== Middle =====\n'
        + '* Parent\n\t* Child\n\t\t* Leaf\n* Sibling\n===== Last section =====\n'
        + 'More text\n'*70)
    home = h.folder / 'Home.txt'
    home.write_text(page)
    (h.folder/'Long.txt').write_text(page.replace('Home','Long').replace('[[Long]]','Intro'))
    orig = home.read_bytes()
    h.launch()
    h.win.resize(1390,820)
    process(390)
    f = h.ext
    c = f.crumbs
    m = f.model
    m.toggle(126)
    enter(f)
    press(c.full)
    at_top(f)
    assert set(m.marks) == {126} and 'More text' not in h.visible()
    print('PASS  Full page restores the top of a long page and keeps an unrelated fold')
    enter(f)
    press(c.links[0])
    at_top(f)
    print('PASS  The page title exits nested zoom without leaving a redundant breadcrumb')
    enter(f)
    key(Gdk.KEY_Left,ctrl)
    assert m.zoom.root.line == 122
    key(Gdk.KEY_Left,ctrl)
    assert m.zoom.root.line == 121
    key(Gdk.KEY_Left,ctrl)
    at_top(f)
    print('PASS  Ctrl+Left climbs from child to parent to heading to the original page')
    enter(f)
    key(Gdk.KEY_Home,ctrl)
    at_top(f)
    enter(f)
    key(Gdk.KEY_F11,ctrl,shift)
    at_top(f)
    print('PASS  Ctrl+Home and the original full-page shortcut both reset cursor and scroll')
    enter(f)
    key(Gdk.KEY_Home,Gdk.KEY_Alt_L)
    at_top(f)
    enter(f)
    btn = next(w for w in h.win.open_page_home._proxies
               if isinstance(w, (Gtk.Button,Gtk.ToolButton)) and w.get_mapped())
    press(btn)
    at_top(f)
    print('PASS  Alt+Home and the Zim Home button exit zoom when Home is already open')
    h.win.resize(630,530)
    process(360)
    enter(f)
    assert c.overflow and c.overflow.get_mapped()
    c.overflow.get_popup().get_children()[0].activate()
    at_top(f)
    print('PASS  A narrow window can return via the page title in the overflow menu')
    h.win.resize(1290,820)
    process(360)
    s = h.find_extension(h.pv,sys.modules['zim.plugins.hoveredit'].HoverEditPageViewExtension).session
    hover(h.tv,'Long')
    s.controller.popup_activated()
    pop = s.editor.folds
    enter(pop)
    press(pop.crumbs.full)
    at_top(pop)
    enter(pop)
    key(Gdk.KEY_Home,ctrl)
    at_top(pop)
    assert not m.zoom.root and set(m.marks) == {126}
    assert s.controller.request_close()
    process(330)
    print('PASS  Both popup return paths stay in the linked page and leave the source alone')
    h.win.open_page(h.PagePath('Long'))
    process(300)
    enter(f)
    key(Gdk.KEY_Home,Gdk.KEY_Alt_L)
    process(380)
    assert h.win.page.name == 'Home' and not f.model.zoom.root and not c.bar.get_mapped()
    assert orig == home.read_bytes()
    print('PASS  Zim Home still changes pages from another page, with no edits to the notebook')
    h.win.close()
    process()
    assert not h.dialogs


if __name__ == '__main__':
    try: run()
    finally: p.lib.XCloseDisplay(p.display)
