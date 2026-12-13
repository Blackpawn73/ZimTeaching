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


def run():
    ctx = g.Context()
    ctx.window.open_page(ZPath('Lecture'))
    g.process(350)
    g.PluginManager.load_plugin('zimslides')
    from zim.plugins.zimslides import SlidesExtension
    from zim.plugins.zimslides.deck import snapshot
    ext = g.find_extension(ctx.host, SlidesExtension)
    tv = ctx.host.textview
    b = tv.get_buffer()
    tv.grab_focus()
    b.place_cursor(b.get_start_iter())
    before = g.snapshot(g.NB_DIR)
    original = text(b)
    assert len(snapshot(b)) == 5
    move(1510,960)
    key(Gdk.KEY_F5, Gdk.KEY_Shift_L)
    g.process(420)
    w = ext.showing
    assert w and w.hover, w
    w.resize(1440,900)
    w.present()
    g.process(600)
    assert w.tv.get_buffer() is not b and not w.tv.get_editable()
    assert 'Teaching cue' not in text(w.tv.get_buffer()) and 'BEGIN SLIDE' not in text(w.tv.get_buffer())
    assert 'Independent photon arrivals' not in text(w.tv.get_buffer())
    print('PASS  Shift+F5 opens a private display. Notes, markers and the hidden answer stay off the slide.')
    s = w.hover
    hover(w.tv,'Noise Physics#shot-noise')
    assert s.is_visible() and s.editor.page.name == 'Noise Physics'
    assert s.editor.pageview.readonly and not s.editor.pageview.textview.get_editable()
    assert s.editor.folds.model.zoom.root.title == 'Shot noise'
    hover(s.editor.pageview.textview,'Statistics#variance')
    assert s.child.is_visible() and s.child.editor.page.name=='Statistics'
    assert s.child.editor.pageview.readonly
    child = s.child.editor.pageview.textview
    move(*point(child,child.get_buffer().get_iter_at_line(2)), 600)
    shot(w, 'ZimSlides-0.4.2-preview.png')
    print('PASS  Actual pointer opens Shot noise, then Variance inside it. Both previews are read-only.')
    key(Gdk.KEY_Escape)
    assert not s.child.is_visible() and s.is_visible()
    key(Gdk.KEY_Escape)
    assert not s.is_visible() and ext.showing is w
    print('PASS  Escape dismisses one preview at a time without advancing the slide.')
    move(1510,960)
    key(Gdk.KEY_space)
    assert w.position.step==1 and 'Independent photon arrivals' in text(w.tv.get_buffer())
    key(Gdk.KEY_Left)
    assert w.position.step==0 and 'Independent photon arrivals' not in text(w.tv.get_buffer())
    print('PASS  Space reveals the answer. Left hides it again.')
    hover(w.tv, 'Noise Physics#shot-noise')
    assert s.is_visible()
    key(Gdk.KEY_Page_Down)
    assert w.position.step==1 and not s.is_visible()
    key(Gdk.KEY_Right)
    assert w.position.index==1
    def has_pic():
        buf = w.tv.get_buffer()
        a = buf.get_start_iter()
        while not a.is_end():
            if a.get_pixbuf():
                return True
            a.forward_char()
        return False
    assert has_pic(), text(w.tv.get_buffer())
    print('PASS  Changing step closes the popup. The next slide contains the saved equation image.')
    key(Gdk.KEY_space)
    key(Gdk.KEY_Right)
    assert w.position.index==2 and has_pic()
    shot(w, 'plot.png')
    key(Gdk.KEY_equal)
    assert w.zoom>1
    key(Gdk.KEY_0)
    assert w.zoom==1
    key(Gdk.KEY_b)
    assert w.dark and w.stack.get_visible_child_name()=='black'
    key(Gdk.KEY_Right)
    key(Gdk.KEY_b)
    assert not w.dark and w.position.index==2
    print('PASS  Plot, zoom, reset and temporary blank screen work. Blanked slides do not advance.')
    key(Gdk.KEY_End)
    assert w.position.index==4
    key(Gdk.KEY_Home)
    assert w.position.index==0
    key(Gdk.KEY_Escape)
    g.process(240)
    assert not ext.showing and w.closed and s._shutdown
    assert text(b)==original and not b.get_modified() and before==g.snapshot(g.NB_DIR)
    assert b.get_insert_iter().get_offset()==0
    print('PASS  End, Home and exit preserve the source, cursor and all notebook bytes.')
    assert ctx.window.get_visible() and tv.get_buffer() is b
    Gtk.Window.present(ctx.window)
    tv.grab_focus()
    g.process(200)
    b.place_cursor(b.get_end_iter())
    ext.insert_slide()
    assert b.get_selection_bounds() and 'BEGIN SLIDE: Slide title' in text(b)
    ctx.host.undo()
    assert text(b)==original
    print('PASS  Insert Slide creates an editable template as one undoable operation.')
    a = b.get_iter_at_line(5)
    b.insert(a,'Live change. ')
    b.place_cursor(b.get_iter_at_line(5))
    assert b.get_modified()
    snap = snapshot(b)
    assert b.get_modified() and 'Live change.' in snap[0].parts[0].tostring()
    ext.present_slides()
    g.process(420)
    # Zim's native focus-out handler can legitimately autosave this source.
    assert b.get_modified() or 'Live change.' in g.read('Lecture')
    assert 'Live change.' in text(ext.showing.tv.get_buffer())
    ext.showing.destroy()
    ctx.host.undo()
    assert text(b)==original
    print('PASS  Snapshot keeps the modified flag. Live edits appear on screen and normal Zim focus-out autosave is respected.')
    ctx.host.save_changes()
    g.process(200)
    g.PluginManager.remove_plugin('zimfold')
    g.process(180)
    b.place_cursor(b.get_start_iter())
    ext.present_slides()
    w = ext.showing
    g.process(400)
    hover(w.tv, 'Noise Physics#shot-noise')
    assert w.hover.is_visible() and w.hover.editor.anchor_note == 'unscoped'
    assert w.hover.editor.pageview.readonly
    w.destroy()
    g.process(150)
    print('PASS  Without ZimFold, the preview opens the full linked page at its heading.')
    g.PluginManager.remove_plugin('hoveredit')
    g.process(180)
    ext.present_slides()
    g.process(380)
    assert ext.showing and ext.showing.hover is None
    ext.showing.go('last')
    assert ext.showing.position.index==4
    g.PluginManager.remove_plugin('zimslides')
    assert not ext.showing
    print('PASS  Standalone slides work without HoverEdit. Disabling ZimSlides closes the window.')
    ctx.window.close()
    g.process(200)
    assert not g.DIALOGS,g.DIALOGS

try:
    run()
finally:
    lib.XCloseDisplay(display)
    shutil.rmtree(g.TMP,ignore_errors=True)
