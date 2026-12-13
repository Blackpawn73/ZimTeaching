"""Simulate the Windows marker font path, file picker and asset conflicts."""
import sys
sys.modules['uuid'] = None
from edit_x11 import *
from gi.repository import GLib
from unittest.mock import patch


def run():
    ctx = g.Context()
    v = ctx.session.inline
    from zim.plugins.hoveredit import inline
    from zim.plugins.hoveredit.attachments import read_image
    inline.WINDOWS_MARKER = True
    def go(name):
        ctx.window.open_page(ZPath(name))
        process(620)
        return next(iter(v.cards.values()))
    c = go('Tray')
    assert v.marker_tag and v.marker_tag in v.buf.get_iter_at_line(next(iter(v.cards))).get_tags()
    assert not v.buf.get_modified() and '↳ [[Items#signal|Signal]]' in g.read('Tray')
    print('PASS  Windows font path tags the marker without dirtying the host.')
    original = g.read('Items')
    c.begin_edit()
    d = c.draft
    d.buf.place_cursor(d.buf.get_end_iter())
    d.invoke('equation')
    assert 'Enable Insert Equation' in d.status.get_text()
    assert not d.files.items and d.value() == d.initial
    print('PASS  Missing Equation Editor gives a local message and leaves the draft unchanged.')
    def choose():
        dialog = next(x for x in Gtk.Window.list_toplevels() if isinstance(x,Gtk.FileChooserDialog))
        dialog.set_filename(str(demo/'Noise_Physics'/'noise.png'))
        GLib.timeout_add(450, lambda: dialog.response(Gtk.ResponseType.OK) or False)
        return False
    GLib.timeout_add(220, choose)
    d.insert_button.get_popup().get_children()[3].activate()
    process(350)
    assert d.files.items and d.tv.has_focus(),d.status.get_text()
    src = next(iter(d.files.items))
    file = Path(g.NB_DIR)/'Items'/src[2:]
    assert src in d.value() and not file.exists()
    d.save()
    assert not c.draft and file.exists() and src in g.read('Items'),d.status.get_text()
    c.undo_save()
    assert g.read('Items') == original
    print('PASS  The Insert menu file chooser imports a local image only on Save.')
    process(310)
    c.begin_edit()
    d = c.draft
    pic = read_image(demo/'Noise_Physics'/'noise.png')
    d.add_picture(pic)
    src = next(iter(d.files.items))
    path = Path(g.NB_DIR)/'Items'/src[2:]
    put('Items','====== Items ======\nChanged source.\n')
    d.save()
    assert c.draft and 'changed' in d.status.get_text() and not path.exists()
    cancel(c)
    print('PASS  An external page change blocks both attachment and wiki writes.')
    c = go('Home')
    c.begin_edit()
    d = c.draft
    it = d.buf.get_start_iter()
    while not it.is_end() and not it.get_pixbuf():
        it.forward_char()
    d.buf.place_cursor(it)
    _,_,stamp = d.files.equation_source(d.notebook,d.page,'./equation.png')
    d.add_picture(pic, 'E=5', d.equation_at_cursor(), stamp)
    folder = Path(g.NB_DIR)/'Noise_Physics'
    tex = folder/'equation.tex'
    before = g.read('Noise Physics')
    tex.write_text('N=100')
    d.save()
    assert c.draft and 'Equation changed' in d.status.get_text(), d.status.get_text()
    assert before == g.read('Noise Physics') and not list(folder.glob('he-*'))
    assert tex.read_text()=='N=100'
    cancel(c)
    print('PASS  A separate edit of the original TeX file blocks equation replacement.')
    c = go('Codes')
    c.begin_edit()
    d = c.draft
    assert d.raw
    d.buf.place_cursor(d.buf.get_end_iter())
    append(d, '\n')
    with d.buf.user_action:
        d.buf.insert_link_at_cursor('A link', 'Home')
    d.add_picture(pic)
    d.save()
    assert not c.draft and '[[Home|A link]]{{./he-' in g.read('Code'),d.status.get_text()
    c.undo_save()
    assert '[[Home|A link]]' not in g.read('Code')
    print('PASS  Wiki fallback serializes new links and images and supports Undo Save.')
    ctx.window.close()
    process(180)

if __name__ == '__main__':
    try: run()
    finally:
        lib.XCloseDisplay(display)
        shutil.rmtree(g.TMP, ignore_errors=True)
