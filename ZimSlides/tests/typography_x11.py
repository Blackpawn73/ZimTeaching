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
    ctx.window.open_page(ZPath('Outline'))
    g.process(470)
    g.PluginManager.load_plugin('zimslides')
    from zim.plugins.zimslides import SlidesExtension
    from zim.plugins.zimslides.typography import FAMILIES
    ext = g.find_extension(ctx.host, SlidesExtension)
    prefs = ext.plugin.preferences
    def open_show():
        b = ctx.host.textview.get_buffer()
        b.place_cursor(b.get_start_iter())
        ctx.host.textview.grab_focus()
        move(1510,960)
        ext.present_slides()
        g.process(400)
        w = ext.showing
        w.resize(1440,900)
        w.present()
        g.process(700)
        key(Gdk.KEY_h)
        g.process(250)
        return w
    def shown(slot):
        b=slot.tv.get_buffer()
        return b.get_text(*b.get_bounds(),False)
    def font(widget):
        fd=widget.get_style_context().get_property('font',Gtk.StateFlags.NORMAL)
        size=fd.get_size()/Pango.SCALE
        if not fd.get_size_is_absolute():
            size *= 96/72
        return fd.get_family(),round(size)
    def close(w):
        w.destroy()
        g.process(220)
        assert not ext.showing
    def choose(name,fallback):
        return name if name in FAMILIES else fallback
    head = choose('DejaVu Serif','Serif')
    sub = choose('DejaVu Sans Mono','Monospace')
    body = choose('Liberation Sans','Sans')
    assert prefs['outline_start']=='Expanded'
    dlg=PluginConfigureDialog(ctx.window,ext.plugin)
    Gtk.Dialog.show_all(dlg)
    Gtk.Window.present(dlg)
    g.process(300)
    for role, name, size in [('heading',head,32),('subtitle',sub,18),('body',body,21)]:
        dlg.form[role+'_font']=name
        dlg.form[role+'_size']=size
    dlg.form['outline_start']='Collapsed'
    g.process(200)
    shot(dlg,'type-settings.png')
    assert dlg.do_response_ok()
    dlg.destroy()
    before = g.snapshot(g.NB_DIR)
    w=open_show()
    assert w.theme.collapsed and '400 electrons' not in shown(w.primary)
    assert len(w.folds.model.marks)==3
    assert w.outline.get_label()=='Expand all'
    print('PASS  Global collapsed start applies to nested lists and headings.')
    w.folds.model.toggle(0)
    g.process(220)
    assert 'Compare' in shown(w.primary) and '400 electrons' not in shown(w.primary)
    key(Gdk.KEY_plus)
    g.process(300)
    assert 'Compare' in shown(w.primary) and '400 electrons' not in shown(w.primary)
    key(Gdk.KEY_Right)
    g.process(300)
    assert '9 electrons' in shown(w.primary)
    key(Gdk.KEY_Left)
    g.process(300)
    assert 'Compare' in shown(w.primary) and '400 electrons' not in shown(w.primary)
    key(Gdk.KEY_o)
    assert not w.folds.model.marks
    key(Gdk.KEY_End)
    g.process(330)
    assert w.folds.model.marks and 'increases' not in shown(w.primary)
    key(Gdk.KEY_Home)
    g.process(340)
    assert not w.folds.model.marks and '400 electrons' in shown(w.primary)
    close(w)
    assert before==g.snapshot(g.NB_DIR)
    print('PASS  Zoom, PAUSE, reverse and revisiting preserve manual folds and a fully expanded exception.')
    ctx.window.open_page(ZPath('Photons'))
    g.process(450)
    w=open_show()
    key(Gdk.KEY_Right)
    g.process(420)
    print('Configured',font(w.title),font(w.subtitle),font(w.tv))
    assert font(w.title)==(head,48) and font(w.subtitle)==(sub,27)
    assert font(w.tv)==(body,32)
    tag=w.tv.get_buffer().get_tag_table().lookup('style-h2')
    assert tag.props.family==head and abs(tag.props.scale*32-48*1.15/1.55)<.01
    key(Gdk.KEY_o)
    w.resize(960,600)
    g.process(650)
    assert font(w.title)==(head,32) and font(w.subtitle)==(sub,18)
    assert font(w.tv)==(body,21)
    assert not w.folds.model.marks
    close(w)
    print('PASS  Three font families and sizes reach GTK and scale at 1440 × 900 and 960 × 600.')
    prefs['outline_start']='Expanded'
    ctx.window.open_page(ZPath('Typography'))
    g.process(470)
    w=open_show()
    assert w.theme.collapsed and w.folds.model.marks
    assert font(w.title)==('Serif',51) and font(w.subtitle)==('Sans',30) and font(w.tv)==('Sans',33)
    shot(w,'type-folded.png')
    key(Gdk.KEY_o)
    g.process(270)
    shot(w,'type-open.png')
    key(Gdk.KEY_Right)
    g.process(300)
    assert '4.24' in shown(w.primary)
    shot(w,'type-solution.png')
    key(Gdk.KEY_Right)
    g.process(400)
    assert len(w._branches())==2 and all(f.model.marks for f in w._branches())
    key(Gdk.KEY_o)
    g.process(330)
    assert not any(f.model.marks for f in w._branches())
    assert all(font(s.tv)==('Sans',33) for s in w.panels.slots[:2])
    shot(w,'type-split.png')
    close(w)
    assert prefs['heading_font']==head and prefs['outline_start']=='Expanded'
    print('PASS  A lecture overrides fonts and outline on both columns without changing global preferences.')
    g.PluginManager.remove_plugin('zimfold')
    g.process(220)
    w=open_show()
    assert not w.folds and 'Poisson' in shown(w.primary) and not w.outline.get_visible()
    close(w)
    print('PASS  Without ZimFold, material remains readable.')
    ctx.window.close()
    g.process(180)


try: run()
finally:
    lib.XCloseDisplay(display)
    shutil.rmtree(g.TMP,ignore_errors=True)
