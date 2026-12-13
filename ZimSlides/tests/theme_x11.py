# SPDX-License-Identifier: GPL-2.0-or-later
"""Uses HoverEdit 0.9.5's disposable Zim GTK test harness in a private Xvfb."""
import os, sys, shutil, zipfile
from pathlib import Path
if os.getenv('HOVEREDIT_ISOLATED_XVFB') != '1':
    raise SystemExit('Run exclusively under isolated Xvfb')
root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(os.environ['HOVEREDIT_SOURCE'])/'tests'/'gui'))
import gui_integration as g
from nested_x11 import hover, move, key, lib, display, point, text
from gi.repository import Gdk, Gtk
from zim.notebook import Path as ZPath
dest = Path(g.PLUGIN_DST).parent
shutil.copytree(root/'TeachingDemo', g.NB_DIR, dirs_exist_ok=True)
stale = Path(g.NB_DIR)/'Noise_Physics'/'equation.tex'
os.utime(stale, (stale.stat().st_atime, stale.stat().st_mtime+120))
if os.getenv('SLIDES_ZIP'):
    with zipfile.ZipFile(os.environ['SLIDES_ZIP']) as z:
        assert all(n.startswith('zimslides/') and '..' not in Path(n).parts for n in z.namelist())
        z.extractall(dest)
else:
    shutil.copytree(root/'zimslides', dest/'zimslides')
shutil.copytree(os.environ['ZIMFOLD_SOURCE'], dest/'zimfold')
g.PluginManager.load_plugin('zimfold')
g.PluginManager.load_plugin('equationeditor')


def shot(w, name):
    if os.getenv('SLIDES_CAPTURE'):
        g.process(180)
        win = w.get_window()
        Gdk.pixbuf_get_from_window(win,0,0,win.get_width(),win.get_height()).savev(
            str(Path(os.environ['SLIDES_CAPTURE'])/name),'png',[],[])


from gi.repository import GLib


def run():
    from gi.repository import Pango
    from zim.gui.preferencesdialog import PluginConfigureDialog
    ctx = g.Context()
    ctx.window.open_page(ZPath('Photons'))
    g.process(470)
    g.PluginManager.load_plugin('zimslides')
    from zim.plugins.zimslides import SlidesExtension
    from zim.plugins.zimslides.theme import GREY, CLASSIC, resolve
    ext = g.find_extension(ctx.host, SlidesExtension)
    prefs = ext.plugin.preferences
    b = ctx.host.textview.get_buffer()
    before = g.snapshot(g.NB_DIR)
    original = text(b)
    def rgb(value):
        return tuple(round(c*255) for c in (value.red,value.green,value.blue))
    def ink(widget):
        return rgb(widget.get_style_context().get_color(Gtk.StateFlags.NORMAL))
    def start():
        b.place_cursor(b.get_start_iter())
        ctx.host.textview.grab_focus()
        move(1510,960)
        ext.present_slides()
        g.process(480)
        w = ext.showing
        w.resize(1440,900)
        w.present()
        g.process(600)
        key(Gdk.KEY_h)
        g.process(240)
        return w
    def close(w):
        w.destroy()
        g.process(300)
        assert not ext.showing
    w = start()
    assert w.theme == GREY
    assert ink(w.title)==(96,96,96) and ink(w.subtitle)==(0,0,0)
    assert ink(w.author)==ink(w.footnote)==(0,0,0)
    assert w.title.get_text().replace('\n',' ')=='Counting photons'
    key(Gdk.KEY_Right)
    g.process(470)
    shot(w,'grey.png')
    buf = w.tv.get_buffer()
    for level in (2,3):
        tag = buf.get_tag_table().lookup('style-h%d'%level)
        assert tag.props.variant==Pango.Variant.SMALL_CAPS
        assert rgb(tag.props.foreground_rgba)==(96,96,96)
    assert ink(w.tv)==ink(w.subtitle)==(0,0,0)
    it = buf.get_iter_at_offset(text(buf).index('shot noise')+1)
    link = buf.get_link_tag(it)
    assert link.props.underline==Pango.Underline.SINGLE
    assert rgb(link.props.foreground_rgba)==(0,0,0)
    print('PASS  Grey headings, black text, black underlined links and small caps in the real slide buffer.')
    hover(w.tv,'Noise Physics#shot-noise')
    assert w.hover.is_visible() and w.hover.editor.pageview.textview.get_buffer().theme==GREY
    key(Gdk.KEY_Escape)
    close(w)
    assert text(b)==original and not b.get_modified() and before==g.snapshot(g.NB_DIR)
    print('PASS  Hover uses the selected scheme. Notebook and source formatting remain unchanged.')

    dlg = PluginConfigureDialog(ctx.window, ext.plugin)
    Gtk.Dialog.show_all(dlg)
    Gtk.Window.present(dlg)
    g.process(260)
    dlg.form['scheme']='Custom'
    dlg.form['heading_color']='#784020'
    dlg.form['subtitle_color']='#112244'
    dlg.form['text_color']='#242424'
    dlg.form['small_caps']=False
    g.process(230)
    shot(dlg,'preferences.png')
    assert dlg.do_response_ok()
    dlg.destroy()
    assert prefs['scheme']=='Custom'
    w = start()
    assert w.theme==resolve(prefs)
    assert ink(w.title)==(120,64,32) and ink(w.subtitle)==(17,34,68)
    assert ink(w.author)==(36,36,36)
    key(Gdk.KEY_Right)
    g.process(350)
    assert w.tv.get_buffer().get_tag_table().lookup('style-h2').props.variant==Pango.Variant.NORMAL
    assert ink(w.tv)==(36,36,36)
    shot(w,'custom.png')
    close(w)
    print('PASS  Zim colour controls set three custom colours and switch small caps off.')

    with b.user_action:
        it=b.get_iter_at_line(2)
        b.place_cursor(it)
        b.set_editmode([])
        b.insert_at_cursor('SCHEME: Classic\n')
    w = start()
    assert w.theme==CLASSIC and ink(w.title)==(19,46,69)
    assert ink(w.subtitle)==(7,111,115)
    assert prefs['scheme']=='Custom'
    shot(w,'classic.png')
    close(w)
    print('PASS  A lecture can select Classic while the global preference stays Custom.')
    ctx.window.close()
    g.process(190)


try: run()
finally:
    lib.XCloseDisplay(display)
    shutil.rmtree(g.TMP,ignore_errors=True)
