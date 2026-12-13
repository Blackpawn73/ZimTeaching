"""Regression for a second pointer press after Edit. Only run on private Xvfb."""
from edit_x11 import g, os, shutil, Path, ZPath, process, press, key, ctrl, Gdk, move, click, point, text, lib, display
from x11_smoke import xt, flush
import sys


def at(d, n):
    return point(d.tv, d.buf.get_iter_at_offset(n))


def run():
    if '--standalone' not in sys.argv:
        shutil.copytree(os.environ['ZIMFOLD_SOURCE'], Path(g.PLUGIN_DST).parent/'zimfold')
        for plugin in ('zimfold','toolbar','tableofcontents','pageindex','tableeditor','equationeditor'):
            g.PluginManager.load_plugin(plugin)
    ctx=g.Context()
    w=ctx.window
    w.resize(1110,880)
    process(750)
    v=ctx.session.inline
    before=g.snapshot(g.NB_DIR)
    print('Version',ctx.mod.__version__, 'plugins',sorted(g.PluginManager.keys()))
    def enter(c):
        assert c.edit_button.get_mapped()
        press(c.edit_button)
        d=c.draft
        assert d and w.get_focus() is d.tv
        process(1100)
        assert d.tv.has_focus()
        return d

    def inside(d, n):
        move(*at(d,n),120)
        click()
        process(950)
        assert w.get_focus() is d.tv and d.tv.has_focus(), 'The parent stole focus on a click inside the draft'
        assert d.buf.get_insert_iter().get_offset()>0
        assert abs(d.buf.get_insert_iter().get_offset()-n)<=1

    c=list(v.cards.values())[0]
    host=v.buf
    mark=host.get_insert_iter().get_offset()
    d=enter(c)
    inside(d,6)
    pos=d.buf.get_insert_iter().get_offset()
    old=text(d.buf)
    key(Gdk.KEY_x)
    assert text(d.buf)==old[:pos]+'x'+old[pos:]
    assert host.get_insert_iter().get_offset()==mark and not host.get_modified()
    key(Gdk.KEY_z,ctrl)
    assert text(d.buf)==old
    print('PASS  Pausing after Edit and clicking within formatted text keeps focus. Typing and Ctrl+Z affect the draft only.')

    move(*at(d,1))
    xt.XTestFakeButtonEvent(display,1,1,0)
    flush()
    for n in (3,6,9,13):
        move(*at(d,n),65)
    xt.XTestFakeButtonEvent(display,1,0,0)
    flush(350)
    assert d.buf.get_has_selection() and d.tv.has_focus() and not host.get_has_selection()
    key(Gdk.KEY_q)
    assert 'q' in text(d.buf) and not host.get_modified()
    key(Gdk.KEY_z,ctrl)
    d.cancel()
    if c.draft: d.cancel()
    process(330)
    assert not c.draft
    print('PASS  Drag selection and replacement stay inside the draft.')
    move(1510,960)
    w.open_page(ZPath('Stable blocks'))
    process(600)
    host=v.buf
    c=list(v.cards.values())[1]
    d=enter(c)
    inside(d,9)
    move(*point(v.tv,host.get_iter_at_line(0)),780)
    assert d.tv.has_focus(), 'Moving across the page should not grab focus'
    click()
    process(400)
    assert w.get_focus() is v.tv
    inside(d,12)
    pos=d.buf.get_insert_iter().get_offset()
    old=text(d.buf)
    key(Gdk.KEY_j)
    assert text(d.buf)==old[:pos]+'j'+old[pos:] and not host.get_modified()
    key(Gdk.KEY_s,ctrl)
    process(450)
    assert not c.draft and c.undo_button.get_mapped() and 'j' in c.body.get_text()
    press(c.undo_button)
    assert not c.last_save
    assert g.read('Lab record').encode()==before['Lab_record.txt'][0]
    print('PASS  Outside click returns to the page. A second click inside restores draft editing. Save and Undo Save work.')
    move(1490,960)
    w.open_page(ZPath('Home'))
    process(480)
    for n in (6,10):
        c=list(v.cards.values())[0]
        d=enter(c)
        inside(d,n)
        key(Gdk.KEY_Escape)
        process(230)
        assert c.draft is None
    print('PASS  Repeated open, text click and Escape work on a section containing an equation.')
    put=Path(g.page_file('Focus test'))
    put.write_text('Content-Type: text/x-zim-wiki\nWiki-Format: zim 0.6\n\n====== Test ======\n↳ [[Lab record#he-76dd4fa627b141ac|Reference]]\n',encoding='utf-8')
    ctx.nb.index.check_and_update()
    ctx.prefs['window_width']=740
    ctx.prefs['window_height']=480
    move(200,190,220)
    s=g.nested(ctx,'Focus test')
    s.controller.popup_activated()
    process(480)
    c=next(iter(s.child.inline.cards.values()))
    d=enter(c)
    inside(d,11)
    key(Gdk.KEY_p)
    assert text(d.buf).count('p')>0 and s.is_visible()
    assert not s.editor.pageview.textview.get_buffer().get_modified()
    d.cancel();d.cancel()
    assert s.controller.request_close()
    print('PASS  Real pointer targeting also works in a transclusion inside a popup.')
    assert g.read('Home').encode()==before['Home.txt'][0]
    assert g.read('Stable blocks').encode()==before['Stable_blocks.txt'][0]
    assert g.read('Lab record').encode()==before['Lab_record.txt'][0]
    assert not g.DIALOGS
    w.close()
    process(200)


if __name__=='__main__':
    try: run()
    finally:
        lib.XCloseDisplay(display)
        shutil.rmtree(g.TMP,ignore_errors=True)
