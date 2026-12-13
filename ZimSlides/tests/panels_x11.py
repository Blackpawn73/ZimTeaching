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
    ctx = g.Context()
    ctx.window.open_page(ZPath('Figures'))
    g.process(450)
    g.PluginManager.load_plugin('zimslides')
    from zim.plugins.zimslides import SlidesExtension
    from zim.plugins.zimslides.layout import FigureChooser
    from zim.plugins.zimslides.deck import snapshot
    ext = g.find_extension(ctx.host,SlidesExtension)
    tv = ctx.host.textview
    b = tv.get_buffer()
    b.place_cursor(b.get_start_iter())
    tv.grab_focus()
    original = text(b)
    before = g.snapshot(g.NB_DIR)
    slides = snapshot(b)
    shapes = [(2,1),(1,2),(2,2),(1,),(2,),(1,1)]
    assert [tuple(map(len,s.rows)) for s in slides]==shapes
    print('PASS  All six layouts parse from the demo notebook.')
    move(1510,960)
    key(Gdk.KEY_F5,Gdk.KEY_Shift_L)
    g.process(490)
    w = ext.showing
    w.resize(1440,900)
    w.present()
    g.process(580)
    slots = w.panels.slots
    def rectangles():
        rows = []
        for slot in slots:
            if slot.active:
                r = slot.get_allocation()
                x,y = slot.translate_coordinates(w,0,0)
                rows.append((x,y,r.width,r.height))
        return rows
    def check(index):
        assert w.position.index==index
        shape = shapes[index]
        rects = rectangles()
        assert len(rects)==sum(shape)
        if len(shape)>1:
            assert abs(rects[0][3]-rects[-1][3])<=1
            assert rects[0][1]+rects[0][3] < rects[-1][1]
        for j,count in enumerate(shape):
            if count==2:
                left,right = rects[sum(shape[:j]):sum(shape[:j])+2]
                assert abs(left[2]-right[2])<=1 and left[0]+left[2]<right[0]
                assert left[1]==right[1]
        for i,specs in enumerate(w.position.slide.rows):
            for j,spec in enumerate(specs):
                slot = slots[2*i+j]
                assert slot.active and not slot.tv.get_editable()
                if spec.image and spec.image_step<=w.position.step:
                    assert slot.picture.get_mapped()
                    pix = slot.picture.image.get_pixbuf()
                    rect = slot.picture.image.get_allocation()
                    assert rect.width==pix.get_width() and rect.height==pix.get_height()
                    assert 0<=rect.x<=slot.picture.get_allocated_width()-rect.width
                    assert 0<=rect.y<=slot.picture.get_allocated_height()-rect.height
                    native = Path(g.NB_DIR)/'Figures'/spec.image[2:]
                    info,x,y = GdkPixbuf.Pixbuf.get_file_info(str(native))
                    assert abs(rect.width/rect.height - x/y)<.04
                if spec.caption:
                    assert slot.caption.get_mapped() and slot.caption.get_text()==spec.caption
        return rects
    from gi.repository import GdkPixbuf
    start = check(0)
    assert not slots[2].surface.get_visible() and not w.footnote.get_visible()
    key(Gdk.KEY_space)
    g.process(430)
    after = check(0)
    assert slots[2].surface.get_visible() and 'relative noise' in text(slots[2].tv.get_buffer())
    assert w.footnote.get_visible()
    print('Top area before and after PAUSE',start[0],after[0])
    assert start == after, (start,after)
    shot(w,'two-one4.png')
    hover(slots[2].tv,'Noise Physics#shot-noise')
    assert slots[2].hover.is_visible() and slots[2].hover.editor.pageview.readonly
    key(Gdk.KEY_Escape)
    assert not slots[2].hover.is_visible() and ext.showing is w
    move(1510,960)
    key(Gdk.KEY_Left)
    g.process(340)
    assert not slots[2].surface.get_visible() and not text(slots[2].tv.get_buffer())
    print('PASS  Two pictures above a delayed full-width explanation, hover and reverse reveal.')
    key(Gdk.KEY_space)
    key(Gdk.KEY_Right)
    g.process(480)
    assert tuple(w.get_size())==(1440,900), w.get_size()
    check(1)
    shot(w,'one-two4.png')
    assert slots[2].folds.model.items and slots[3].folds.model.items
    key(Gdk.KEY_o)
    assert slots[2].folds.model.marks and slots[3].folds.model.marks
    key(Gdk.KEY_o)
    g.process(260)
    assert not slots[2].folds.model.marks and not slots[3].folds.model.marks
    hover(slots[3].tv,'Noise Physics#shot-noise')
    assert slots[3].hover.is_visible()
    move(1510,960)
    key(Gdk.KEY_Right)
    g.process(420)
    assert not slots[3].hover.is_visible()
    print('PASS  One picture over two independent foldable text columns. Hover works in the right column.')
    assert tuple(w.get_size())==(1440,900), w.get_size()
    check(2)
    shot(w,'four4.png')
    w.resize(930,620)
    g.process(650)
    assert tuple(w.get_size())==(930,620),w.get_size()
    check(2)
    shot(w,'smallfour4.png')
    w.resize(1440,900)
    g.process(650)
    print('PASS  Four figures fit at 1440 × 900 and 930 × 620 with correct aspect ratios.')
    for i,name in ((3,'single4.png'),(4,'two4.png'),(5,'stack4.png')):
        key(Gdk.KEY_Right)
        g.process(420)
        check(i)
        shot(w,name)
    print('PASS  Single, two-across and two-stacked layouts fit without cropping.')
    key(Gdk.KEY_Home)
    g.process(330)
    check(0)
    key(Gdk.KEY_Escape)
    g.process(240)
    assert not ext.showing and w.closed and all(s.hover is None and s.folds is None for s in slots)
    assert original==text(b) and not b.get_modified() and before==g.snapshot(g.NB_DIR)
    print('PASS  Closing the presentation releases the panel sessions and preserves the source and images.')
    b.place_cursor(b.get_end_iter())
    def choose():
        d = next(x for x in Gtk.Window.list_toplevels() if isinstance(x,FigureChooser))
        shot(d,'chooser4.png')
        d.buttons[3].clicked()
        return False
    GLib.timeout_add(260,choose)
    ext.insert_figure_slide()
    assert 'BEGIN SLIDE: Slide title\n\nCOLUMN\n\nROW\n\nEND SLIDE\n' in text(b)
    ctx.host.undo()
    assert text(b)==original
    print('PASS  The visual picker inserts a two-over-one template in one undoable step.')
    ctx.window.close()
    g.process(200)


try: run()
finally:
    lib.XCloseDisplay(display)
    shutil.rmtree(g.TMP,ignore_errors=True)
