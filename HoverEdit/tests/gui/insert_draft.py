"""Private Xvfb only. Test real GTK shortcuts, Zim dialogs and TeX."""
import sys
sys.modules['uuid'] = None
from edit_x11 import *
from gi.repository import GLib, GdkPixbuf
import re
from unittest.mock import patch


def run():
    g.PluginManager.load_plugin('equationeditor')
    ctx = g.Context()
    v = ctx.session.inline
    ctx.window.resize(1010,900)
    process(550)
    from zim.plugins.hoveredit.picker import LinkPicker
    from zim.plugins.hoveredit.attachments import read_image
    def go(name):
        ctx.window.open_page(ZPath(name))
        process(620)
        return next(iter(v.cards.values()))
    def begin(c):
        c.begin_edit()
        process(120)
        assert c.draft, c.title.get_text()
        d = c.draft
        d.buf.place_cursor(d.buf.get_end_iter())
        assert ctx.window.get_focus() is d.tv
        return d
    def save(c):
        d = c.draft
        d.save()
        process(450)
        assert not c.draft, d.status.get_text()
    def eq(d, expr, original=''):
        seen = []
        def change(dialog):
            assert type(dialog).__name__ == 'ImageGeneratorDialog', type(dialog)
            seen.append(dialog.get_text())
            b = dialog.textview.get_buffer()
            b.set_text(expr)
            b.set_modified(True)
            assert dialog.do_response_ok() is not False
            dialog.destroy()
        g.zim.gui.widgets.TEST_MODE_RUN_CB = change
        try:
            key(Gdk.KEY_e, ctrl)
            process(240)
        finally:
            g.zim.gui.widgets.TEST_MODE_RUN_CB = g.dialog_cb
        assert seen == [original], (seen,d.status.get_text())
        assert d.files.items and ctx.window.get_focus() is d.tv, d.status.get_text()
        src = list(d.files.items)[-1]
        assert src in d.value(), (d.value(),d.status.get_text())
        return src
    host = g.read('Tray')
    original = g.read('Items')
    c = go('Tray')
    chooser = LinkPicker(ctx.host)
    chooser.show_all()
    assert chooser.inline.get_image().get_pixbuf() and chooser.inline.get_always_show_image()
    chooser.destroy()
    assert c.open_button.get_image().get_pixbuf() and c.undo_button.get_image().get_pixbuf()
    print('PASS  Inline, Open and Undo icons use bundled pixels.')
    d = begin(c)
    append(d, ' ')
    def link(dialog):
        assert dialog.pageview.page.name == 'Items'
        dialog.form['href'] = 'Materials'
        dialog.form['text'] = 'Devices'
        assert dialog.do_response_ok()
        dialog.destroy()
    g.zim.gui.widgets.TEST_MODE_RUN_CB = link
    key(Gdk.KEY_l, ctrl)
    process(220)
    g.zim.gui.widgets.TEST_MODE_RUN_CB = g.dialog_cb
    assert '[[Materials|Devices]]' in d.value(), (d.value(),d.status.get_text())
    append(d, ' ')
    seen = []
    def heading():
        dialog = next(x for x in Gtk.Window.list_toplevels() if isinstance(x, LinkPicker))
        try:
            dialog.query.set_text('Materials#band')
            row = dialog.selected()
            seen.append((dialog.source.name, dialog.inline.get_visible(), row[2]))
            dialog.response(Gtk.ResponseType.OK)
        except Exception:
            dialog.response(Gtk.ResponseType.CANCEL)
            raise
        return False
    GLib.timeout_add(200, heading)
    key(Gdk.KEY_h,ctrl,shift)
    process(200)
    assert seen == [('Items',False,'Materials#band-gap')], (seen,d.status.get_text())
    assert '[[Materials#band-gap|Band gap]]' in d.value(),d.value()
    assert g.read('Items') == original and g.read('Tray') == host
    save(c)
    assert '[[Materials#band-gap|Band gap]]' in g.read('Items') and 'Devices' in c.body.get_text()
    c.undo_save()
    assert g.read('Items') == original
    print('PASS  Ctrl+L and Ctrl+Shift+H bind to the source draft. Saving and undo preserve the host.')
    folder = Path(g.NB_DIR)/'Items'
    d = begin(c)
    append(d, ' ')
    src = eq(d, 'E=mc^2')
    file = folder / src[2:]
    assert not file.exists() and not file.with_suffix('.tex').exists()
    key(Gdk.KEY_z,ctrl)
    assert src not in d.value()
    key(Gdk.KEY_y,ctrl)
    assert src in d.value(),d.value()
    save(c)
    assert file.read_bytes().startswith(b'\x89PNG') and file.with_suffix('.tex').read_text()=='E=mc^2'
    assert src in g.read('Items') and c.images[0]
    c.undo_save()
    assert g.read('Items') == original and file.exists()
    print('PASS  Ctrl+E renders with LaTeX. Draft undo/redo, attachment creation and Undo Save work.')
    c = go('Home')
    old = g.read('Noise Physics')
    folder = Path(g.NB_DIR)/'Noise_Physics'
    original_files = {p.name:p.read_bytes() for p in folder.iterdir() if p.is_file()}
    def select_eq(d):
        it = d.buf.get_start_iter()
        while not it.is_end() and not it.get_pixbuf():
            it.forward_char()
        assert it.get_pixbuf()
        d.buf.place_cursor(it)
    d = begin(c)
    select_eq(d)
    src = eq(d, 'N=42',original_files['equation.tex'].decode())
    assert not (folder/src[2:]).exists()
    cancel(c)
    assert old == g.read('Noise Physics') and not (folder/src[2:]).exists()
    d = begin(c)
    select_eq(d)
    src = eq(d, 'N=37', original_files['equation.tex'].decode())
    save(c)
    assert src in g.read('Noise Physics') and (folder/src[2:]).with_suffix('.tex').read_text()=='N=37'
    assert all((folder/k).read_bytes()==v for k,v in original_files.items())
    c.undo_save()
    assert old == g.read('Noise Physics')
    print('PASS  Existing equation editing uses new files, cancel writes nothing and undo restores the old pair.')
    c = go('Tray')
    folder = Path(g.NB_DIR)/'Items'
    d = begin(c)
    pic = read_image(demo/'Noise_Physics'/'noise.png')
    cb = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
    cb.set_image(pic)
    key(Gdk.KEY_v,ctrl)
    process(380)
    assert d.files.items, d.status.get_text()
    src = next(iter(d.files.items))
    file = folder / src[2:]
    assert not file.exists()
    f = c.target.page.source_file
    with patch.object(f,'writelines_with_etag',side_effect=OSError('simulated disk full')):
        d.save()
        assert c.draft and not file.exists() and g.read('Items')==original
    save(c)
    assert file.exists() and src in g.read('Items') and c.images[0]
    assert g.read('Tray')==host
    c.undo_save()
    assert g.read('Items') == original
    print('PASS  Ctrl+V image, simulated write failure rollback, retry and undo.')
    d = begin(c)
    d.add_picture(pic)
    src = next(iter(d.files.items))
    file = folder / src[2:]
    go('Home')
    assert not file.exists()
    c = go('Tray')
    d = begin(c)
    assert d.path and src in d.value() and not d.raw
    file.write_bytes(b'collision')
    d.save()
    assert c.draft and file.read_bytes()==b'collision' and g.read('Items')==original
    file.unlink()
    save(c)
    assert file.exists() and src in g.read('Items')
    c.undo_save()
    print('PASS  Recovered draft keeps its staged image and never overwrites a filename collision.')
    ctx.window.close()
    process(180)

if __name__ == '__main__':
    try: run()
    finally:
        lib.XCloseDisplay(display)
        shutil.rmtree(g.TMP, ignore_errors=True)
