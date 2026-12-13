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
    ctx.window.open_page(ZPath('Photons'))
    g.process(470)
    g.PluginManager.load_plugin('zimslides')
    from zim.plugins.zimslides import SlidesExtension
    from zim.plugins.zimslides.layout import Contents
    from zim.plugins.zimslides.deck import snapshot
    ext = g.find_extension(ctx.host, SlidesExtension)
    tv = ctx.host.textview
    b = tv.get_buffer()
    tv.grab_focus()
    b.place_cursor(b.get_start_iter())
    before = g.snapshot(g.NB_DIR)
    original = text(b)
    slides = snapshot(b)
    print([(s.kind,s.title,s.picture,len(s.parts)) for s in slides])
    assert len(slides)==5
    move(1510,960)
    key(Gdk.KEY_F5, Gdk.KEY_Shift_L)
    g.process(480)
    w = ext.showing
    assert w and w.hover
    w.resize(1440,900)
    w.present()
    g.process(720)
    key(Gdk.KEY_h)
    g.process(260)
    assert not w.controls.get_visible() and w.footnote.get_mapped()
    shot(w,'cover3.png')
    key(Gdk.KEY_h)
    g.process(200)
    assert w.controls.get_visible()
    assert tuple(w.get_size())==(1440,900),w.get_size()
    assert w.picture.get_mapped() and w.picture.image.get_pixbuf()
    assert ' '.join(w.title.get_text().split())=='Counting photons' and w.author.get_text()=='Example lecturer'
    assert w.subtitle.get_text()=='What sets the noise floor?' and 'Simulated' in w.footnote.get_text()
    assert not text(w.tv.get_buffer()).strip() and not b.get_modified()
    print('PASS  Title, subtitle, author, real Zim attachment and footnote appear once in the cover.')
    w.resize(930,620)
    g.process(570)
    shot(w,'smallcover3.png')
    pic = w.picture.image.get_pixbuf()
    rect = w.picture.image.get_allocation()
    assert rect.width==pic.get_width() and rect.height==pic.get_height(),(rect.width,rect.height,pic.get_width(),pic.get_height())
    assert rect.x>=0 and rect.y>=0
    assert rect.x+rect.width <= w.picture.get_allocated_width()
    assert rect.y+rect.height <= w.picture.get_allocated_height()
    assert pic.get_width() <= w.picture.get_allocated_width()
    assert pic.get_height() <= w.picture.get_allocated_height()
    assert tuple(w.get_size())==(930,620),w.get_size()
    assert '…' not in w.title.get_text() and w.footnote.get_mapped()
    print('PASS  Window resize fits the picture, retaining its aspect ratio.')
    w.resize(1440,900)
    g.process(440)
    key(Gdk.KEY_space)
    g.process(400)
    buf = w.tv.get_buffer()
    shot(w,'body3.png')
    print(repr(text(buf)),[(s.line,s.level,s.title) for s in w.folds.model.items])
    assert not w.picture.get_visible() and w.title.get_text()=='A pixel in the dark'
    assert 'HEADING:' not in text(buf) and 'FOOTNOTE:' not in text(buf)
    assert '4.24' not in w.footnote.get_text() and 'Where do they meet' not in text(buf)
    assert [(s.level,s.title) for s in w.folds.model.items] == [(2,'Light arriving at the pixel'),(3,'Shot noise'),(2,'Reading out the pixel')]
    hover(w.tv,'Noise Physics#shot-noise')
    assert w.hover.is_visible()
    key(Gdk.KEY_Escape)
    move(1510,960)
    m = w.folds.model
    m.zoom.focus(m.items[1].line)
    g.process(300)
    assert m.zoom.root.title=='Shot noise'
    key(Gdk.KEY_o)
    assert not m.zoom.root
    print('PASS  Heading directives become two real ZimFold levels and keep native hover links.')
    key(Gdk.KEY_space)
    g.process(340)
    shot(w,'revealed3.png')
    assert '4.24' in w.footnote.get_text() and '9 electrons' in text(w.tv.get_buffer())
    assert len(w.folds.model.items)==4
    key(Gdk.KEY_Left)
    assert '4.24' not in w.footnote.get_text()
    key(Gdk.KEY_Right)
    w.folds.model.toggle(0)
    g.process(320)
    assert w.folds.model.marks
    print('PASS  Footnotes respect PAUSE and reverse reveals.')
    def jump(q, accept=True):
        seen=[]
        def pick():
            d=next((x for x in Gtk.Window.list_toplevels() if isinstance(x,Contents)),None)
            if d:
                try:
                    d.query.set_text(q)
                    seen.append(d.selected())
                    assert len(d.store)==1
                    if accept:
                        d.query.emit('activate')
                    else:
                        d.response(Gtk.ResponseType.CANCEL)
                except Exception:
                    d.response(Gtk.ResponseType.CANCEL)
                    raise
            return False
        GLib.timeout_add(260,pick)
        key(Gdk.KEY_t)
        g.process(320)
        assert len(seen)==1
        return seen[0]
    assert jump('pixel would')==3
    assert w.position.index==3 and w.position.step==0 and w.return_btn.get_visible()
    assert not w.footnote.get_visible()
    assert jump('1', False)==0 and w.position.index==3
    assert jump('005')==4 and w.position.index==4
    shot(w,'closing3.png')
    assert w.title.get_text()=='Thank you' and 'Questions' in w.subtitle.get_text()
    assert 'illumination' in text(w.tv.get_buffer())
    key(Gdk.KEY_r)
    assert w.position.index==3
    key(Gdk.KEY_r)
    assert w.position.index==1 and w.position.step==1 and w.folds.model.marks
    assert '4.24' in w.footnote.get_text() and not w.return_btn.get_visible()
    print('PASS  T jumps by title or number. Cancel and two returns preserve the reveal, folds and note.')
    key(Gdk.KEY_Escape)
    g.process(330)
    assert not ext.showing and w.closed and text(b)==original and not b.get_modified()
    assert before==g.snapshot(g.NB_DIR) and b.get_insert_iter().get_offset()==0
    print('PASS  Presenting leaves notebook bytes, source text, cursor and modified flag intact.')
    for action,marker in ((ext.insert_title_slide,'BEGIN TITLE SLIDE: Presentation title'),
                          (ext.insert_closing_slide,'BEGIN CLOSING SLIDE: Thank you')):
        b.place_cursor(b.get_end_iter())
        action()
        assert marker in text(b) and b.get_has_selection()
        ctx.host.undo()
        assert text(b)==original
    print('PASS  Opening and closing templates are each a single undo step.')
    ctx.window.close()
    g.process(150)


try: run()
finally:
    lib.XCloseDisplay(display)
    shutil.rmtree(g.TMP,ignore_errors=True)
