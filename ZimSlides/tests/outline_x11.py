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


from x11_smoke import click, xt, flush


def run():
    ctx = g.Context()
    ctx.window.open_page(ZPath('Outline'))
    g.process(450)
    g.PluginManager.load_plugin('zimslides')
    from zim.plugins.zimslides import SlidesExtension
    ext = g.find_extension(ctx.host, SlidesExtension)
    editor = ctx.host.textview.get_buffer()
    editor.place_cursor(editor.get_start_iter())
    fm = g.PluginManager.get('zimfold').models[editor]
    before = g.snapshot(g.NB_DIR)
    initial = set(fm.marks)
    move(1510,960)
    ext.present_slides()
    w = ext.showing
    w.resize(1350,840)
    w.present()
    g.process(720)
    def press(btn, ctrl=False):
        assert btn.get_mapped()
        x,y = btn.translate_coordinates(w,0,0)
        _,a,b = w.get_window().get_origin()
        move(x+a+btn.get_allocated_width()//2,y+b+btn.get_allocated_height()//2,120)
        code = lib.XKeysymToKeycode(display,Gdk.KEY_Control_L)
        if ctrl:
            xt.XTestFakeKeyEvent(display,code,1,0)
            flush()
        click()
        if ctrl:
            xt.XTestFakeKeyEvent(display,code,0,0)
            flush()
        move(1510,960)
        g.process(380)
    def visible():
        b = w.tv.get_buffer()
        return b.get_text(*b.get_bounds(), False)
    def arrow(title):
        return next(b for b in w.folds.pool if b.get_mapped() and b.fold_key[0].title.startswith(title))
    m = w.folds.model
    print('Branches', [(s.line,s.kind,s.title) for s in m.items])
    assert m is not fm and not m.preferences['remember'] and not m.buf.get_modified()
    assert w.outline.get_mapped() and 'Crossover' not in text(m.buf)
    assert '400 electrons' in visible() and len(m.items)==3
    shot(w,'ZimSlides-0.4.2-outline.png')
    press(arrow('Compare'))
    assert 'Compare' in visible() and '400 electrons' not in visible()
    assert 'constant' in visible()
    print('PASS  A real click folds the indented bullets and preserves the other section.')
    press(w.outline)
    assert not m.marks and '400 electrons' in visible()
    key(Gdk.KEY_o)
    g.process(310)
    assert 'Compare' not in visible() and 'constant' not in visible() and 'Photon arrivals' in visible()
    press(arrow('Photon'))
    assert 'Compare' in visible() and '400 electrons' not in visible()
    assert 'constant' not in visible()
    print('PASS  O collapses the outline. Opening a heading retains its nested fold.')
    hover(w.tv,'Noise Physics#shot-noise')
    assert w.hover.is_visible() and w.hover.editor.pageview.readonly
    key(Gdk.KEY_Escape)
    assert not w.hover.is_visible() and ext.showing is w
    print('PASS  Hover and Escape work on a partially collapsed slide.')
    move(1510,960)
    key(Gdk.KEY_plus)
    g.process(380)
    assert 'Compare' in visible() and '400 electrons' not in visible() and 'constant' not in visible()
    key(Gdk.KEY_space)
    g.process(280)
    assert w.position.step==1 and 'Crossover' in visible() and '9 electrons' in visible()
    key(Gdk.KEY_Left)
    g.process(280)
    assert 'Crossover' not in text(w.tv.get_buffer()) and 'constant' not in visible()
    print('PASS  Font zoom retains folds. PAUSE reveals the next step. Left restores the old outline.')
    press(arrow('Photon'),True)
    assert w.folds.model.zoom.root and 'Readout electronics' not in visible()
    key(Gdk.KEY_o)
    g.process(270)
    assert not w.folds.model.zoom.root and '400 electrons' in visible()
    print('PASS  Ctrl+click focuses one branch. O returns to the full slide.')
    key(Gdk.KEY_End)
    g.process(680)
    card = next(iter(w.hover.inline.cards.values()))
    assert card.get_mapped() and not card.edit_button.get_visible()
    press(arrow('Counting'))
    assert not card.get_mapped() and 'Discussion' in visible()
    press(arrow('Counting'))
    assert card.get_mapped() and not card.edit_button.get_visible()
    print('PASS  Folded transclusions disappear and return read-only.')
    key(Gdk.KEY_o)
    g.process(180)
    assert not card.get_mapped()
    key(Gdk.KEY_Home)
    key(Gdk.KEY_End)
    g.process(450)
    assert w.folds.model.marks and not next(iter(w.hover.inline.cards.values())).get_mapped()
    assert fm.marks.keys()==initial and not fm.dirty and not editor.get_modified()
    assert g.snapshot(g.NB_DIR)==before
    print('PASS  Slide navigation retains folds without touching the editor or notebook.')
    w.destroy()
    g.process(220)
    assert w.closed and w.folds is None
    g.PluginManager.remove_plugin('hoveredit')
    g.process(180)
    ext.present_slides()
    w=ext.showing
    w.present()
    g.process(660)
    assert w.folds and not w.hover
    key(Gdk.KEY_o)
    assert w.folds.model.marks
    g.PluginManager.remove_plugin('zimfold')
    g.process(520)
    assert w.folds is None and not w.outline.get_visible() and '400 electrons' in visible()
    print('PASS  Folding works without HoverEdit. Disabling ZimFold restores all slide text.')
    w.destroy()
    ctx.window.close()
    g.process(200)


try: run()
finally:
    lib.XCloseDisplay(display)
    shutil.rmtree(g.TMP,ignore_errors=True)
