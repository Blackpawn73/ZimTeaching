"""Reopen a page with a saved deep cursor and exercise explicit view recovery."""
import sys
import pointer as p
from pointer import h, Gtk, Gdk, process, key, ctrl
from zoom_input import press
from popup import hover


def top(f):
    process(490)
    m = f.model
    assert not m.zoom.root and not f.crumbs.bar.get_mapped()
    assert m.buf.get_insert_iter().is_start()
    assert f.tv.get_visible_rect().y == 0, f.tv.get_visible_rect().y
    assert f.tv.get_line_yrange(m.buf.get_start_iter())[1] > 0
    assert not m.buf.get_start_iter().has_tag(m.tag)


def run():
    path = h.folder/'Home.txt'
    page = ('Content-Type: text/x-zim-wiki\nWiki-Format: zim 0.6\n\n====== Home ======\n'
        + '[[Lists]]\n' + 'Earlier paragraph\n'*169
        + '===== Field notes =====\n* Parent\n\t* Child\n'
        + '\t\t* Private test content\n'*110 + '* Sibling\n===== Last =====\n' + 'After\n'*140)
    path.write_text(page)
    h.launch()
    h.win.preferences['always_use_last_cursor_pos'] = True
    f = h.ext
    f.model.zoom.focus(173)
    process(290)
    b = f.model.buf
    loc = b.get_iter_at_line(259)
    b.place_cursor(loc)
    h.tv.scroll_to_iter(loc,.1,True,0,.5)
    process(420)
    assert h.tv.get_visible_rect().y > 100
    h.win.open_page(h.PagePath('Lists'))
    process(320)
    f.model.zoom.focus(5)
    process(270)
    key(Gdk.KEY_Home,Gdk.KEY_Alt_L)
    assert h.win.page.name == 'Home'
    top(f)
    assert f.model.zoom.last_return == 'Zim Home'
    print('PASS  Alt+Home overrides the saved cursor after leaving a deeply zoomed page')
    m = f.model
    b = m.buf
    loc = b.get_iter_at_line(259)
    b.place_cursor(loc)
    h.tv.scroll_to_iter(loc,.1,True,0,.5)
    process(410)
    key(Gdk.KEY_Home,Gdk.KEY_Alt_L)
    top(f)
    print('PASS  Repeated Home works even after the breadcrumb has gone')
    m.toggle(285)
    m.zoom.focus(173)
    process(270)
    press(f.crumbs.full)
    top(f)
    assert set(m.marks)=={285} and 'After' not in h.visible()
    print('PASS  Normal Full page restores a visible first line and keeps folds')
    # Simulate stale visual state after zoom bookkeeping has ended.
    m.zoom.focus(173)
    process(290)
    m.zoom.clear()
    assert b.get_start_iter().has_tag(m.tag)
    key(Gdk.KEY_Home,ctrl)
    top(f)
    assert set(m.marks)=={285}
    print('PASS  Ctrl+Home repairs stale hidden ranges without resetting valid folds')
    m.toggle(173)
    m.zoom.focus(173)
    key(Gdk.KEY_Home,ctrl,Gdk.KEY_Alt_L)
    top(f)
    assert 'Private test content' in h.visible() and 'After' in h.visible() and not m.marks
    assert m.zoom.last_return=='Show entire page once',m.zoom.last_return
    assert not h.pv.page.modified and path.read_text()==page
    h.win.open_page(h.PagePath('Lists'))
    process(260)
    h.win.open_page(h.PagePath('Home'))
    process(380)
    m = f.model
    assert set(m.marks)=={173,285},m.marks
    print('PASS  Show Entire Page Once exposes all text without replacing saved folds or editing files')
    f.model.zoom.focus(173)
    process(290)
    status = f._view_status()
    assert 'Zoom: line 174' in status and 'Hidden by ZimFold: yes' in status
    assert 'Private test content' not in status and 'Field notes' not in status
    f.zimfold_status()
    process(290)
    d = next(w for w in Gtk.Window.list_toplevels() if isinstance(w,Gtk.MessageDialog) and w.get_mapped())
    d.response(Gtk.ResponseType.CLOSE)
    process(180)
    assert m.zoom.root.line==173
    print('PASS  The status dialog reports the visible state without notebook text or changing zoom')
    f.zimfold_show_once()
    top(f)
    hover(h.tv,'Lists')
    s=h.find_extension(h.pv,sys.modules['zim.plugins.hoveredit'].HoverEditPageViewExtension).session
    s.controller.popup_activated()
    pop=s.editor.folds
    pop.tv.grab_focus()
    pop.model.toggle(4)
    pop.model.zoom.focus(4)
    process(320)
    assert 'Popup' in f._view_status()
    key(Gdk.KEY_Home,ctrl,Gdk.KEY_Alt_L)
    top(pop)
    assert not pop.model.marks and pop.model.zoom.last_return=='Show entire page once'
    assert s.controller.request_close()
    process(220)
    assert path.read_text()==page
    print('PASS  A focused popup can recover independently')
    h.win.close()
    process()


if __name__=='__main__':
    try: run()
    finally: p.lib.XCloseDisplay(p.display)
