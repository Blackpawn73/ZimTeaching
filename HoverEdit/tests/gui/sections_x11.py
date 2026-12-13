"""Heading and autocomplete tests on a disposable Zim notebook, using XTest."""
import os, sys, traceback
from pathlib import Path
import gui_integration as g
from nested_x11 import key, hover, process, move, display, lib, Gdk
from gi.repository import Gtk, GLib

ctrl, shift, alt = Gdk.KEY_Control_L, Gdk.KEY_Shift_L, Gdk.KEY_Alt_L
header = 'Content-Type: text/x-zim-wiki\nWiki-Format: zim 0.6\n\n'
home = Path(g.NB_DIR)/'Home.txt'
other = Path(g.NB_DIR)/'Noise_Physics.txt'
home.write_text(header + '''====== Home ======
[[Noise Physics#shot-noise|Shot noise]]
[[Noise Physics#read-noise|Read noise]]
[[#local-notes|Local notes]]

===== Local notes =====
An unsaved idea.

===== Another section =====
Other text.
''')
other.write_text(header + '''====== Noise Physics ======
Intro text.
===== Shot noise =====
Photons arrive independently.
==== Worked example ====
Collect 100 electrons.
See [[Research:Semiconductor Physics#band-gap|Band gap]].

===== Read noise =====
Amplifier noise.
===== Calibration =====
{{id: stable}}
A calibration line.
===== Read noise =====
Duplicate.
===== Empty =====
===== End =====
Final text.
''')


def visible(s):
    b=s.editor.pageview.textview.get_buffer()
    return b.get_text(*b.get_bounds(),False)


def capture(widget, filename):
    if os.getenv('HE_CAPTURE'):
        win = widget.get_window()
        Gdk.pixbuf_get_from_window(win,0,0,win.get_width(),win.get_height()).savev(
            os.path.join(os.environ['HE_CAPTURE'],filename),'png',[],[])


def choose(query, part=None, cancel=False):
    from zim.plugins.hoveredit.picker import LinkPicker
    done=[]
    def select():
        d=next((d for d in Gtk.Window.list_toplevels() if isinstance(d,LinkPicker)),None)
        if d is None:
            return False
        try:
            d.query.set_text(query)
            if part is not None:
                key(Gdk.KEY_Tab)
                assert d.query.get_text().endswith('#'),d.query.get_text()
                if query=='noise phy':
                    assert sum(r[3]=='Read noise' for r in d.store)==1
                    assert any('first match' in r[1] for r in d.store)
                    process(130)
                    capture(d,'HoverEdit-0.7-picker.png')
                d.query.set_text(d.query.get_text()+part)
            if not cancel:
                assert d.selected() is not None, list(d.store)
                done.append(tuple(d.selected()))
                key(Gdk.KEY_Return)
            else:
                done.append(True)
                key(Gdk.KEY_Escape)
        except Exception:
            traceback.print_exc()
            d.response(Gtk.ResponseType.CANCEL)
        return False
    GLib.timeout_add(280,select)
    key(Gdk.KEY_h,ctrl,shift)
    process(520)
    assert done, 'Heading picker did not handle the key'
    return done[0]


def run():
    dest=Path(g.PLUGIN_DST).parent/'zimfold'
    g.shutil.copytree(os.environ['ZIMFOLD_SOURCE'],dest,ignore=g.shutil.ignore_patterns('__pycache__'))
    g.PluginManager.load_plugin('zimfold')
    c=g.Context()
    s=c.session
    tv=c.host.textview
    main=tv.get_buffer()
    before=home.read_bytes(),other.read_bytes()
    hover(tv,'Noise Physics#shot-noise')
    assert c.window.get_focus() is tv and not main.get_modified()
    assert s.editor.folds.crumbs.bar.get_mapped() and s.editor.folds.crumbs.current.get_text()=='Shot noise'
    assert visible(s).startswith('Shot noise') and 'Worked example' in visible(s)
    assert 'Intro text' not in visible(s) and 'Read noise' not in visible(s)
    capture(s.popup.popover,'HoverEdit-0.7-section.png')
    print('PASS  Actual hover shows the requested heading, its body and descendants, retaining host focus')
    hover(c.preview.textview,'Research:Semiconductor Physics#band-gap')
    assert s.child and 'Silicon' in visible(s.child) and 'Mobility' not in visible(s.child)
    key(Gdk.KEY_Escape)
    assert s.is_visible() and not s.child.is_visible()
    print('PASS  A heading link inside a section opens an independent nested section')
    s.controller.popup_activated()
    c.preview.textview.grab_focus()
    assert s.follow('#read-noise')
    process(300)
    assert 'Amplifier noise' in visible(s) and 'Duplicate' not in visible(s)
    key(Gdk.KEY_Left,alt)
    process(270)
    assert 'Photons' in visible(s) and 'Amplifier' not in visible(s)
    key(Gdk.KEY_Right,alt)
    assert 'Amplifier noise' in visible(s)
    assert s.follow('#stable') and visible(s).startswith('Calibration')
    assert 'Duplicate' not in visible(s)
    print('PASS  In-place navigation, Back, Forward, duplicate-first and explicit anchor under a heading')
    assert s.follow('#gone')
    assert s.editor.anchor_note=='missing' and not s.editor.folds.model.zoom.root and 'Intro text' in visible(s)
    assert s.follow('#empty') and s.editor.anchor_note=='unscoped'
    assert s.controller.request_close()
    process(250)
    assert before==(home.read_bytes(),other.read_bytes())
    print('PASS  Missing and empty headings fall back safely without modifying files')
    move(10,110,220)
    hover(tv,'Noise Physics#shot-noise')
    s.controller.popup_activated()
    child=c.preview.textview
    child.grab_focus()
    b=child.get_buffer()
    it=b.get_iter_at_line(3)
    it.forward_to_line_end()
    b.place_cursor(it)
    for letter in 'abc': key(ord(letter))
    process(320)
    assert s.editor.folds.model.zoom.root.title=='Shot noise'
    assert s.controller.request_close()
    process(360)
    assert other.read_text()==before[1].decode().replace('independently.', 'independently.abc'),other.read_text()
    assert home.read_bytes()==before[0]
    print('PASS  Editing a scoped popup changes only the intended original line on disk')
    move(10,110,220)
    hover(tv,'#local-notes')
    assert s.editor.mode=='shared' and c.preview.readonly
    assert 'An unsaved idea' in visible(s) and 'Other text' not in visible(s)
    assert c.preview.textview.get_buffer() is not main and not main.get_modified()
    s.controller.request_close()
    process(210)
    print('PASS  Same-page reference uses an isolated read-only section')
    move(10,110,180)
    tv.grab_focus()
    main.place_cursor(main.get_end_iter())
    assert choose('noise phy','shot')[2]=='Noise Physics#shot-noise'
    assert main.get_modified()
    c.host.save_changes()
    assert '[[Noise Physics#shot-noise|Shot noise]]' in home.read_text().splitlines()[-1]
    key(Gdk.KEY_z,ctrl)
    c.host.save_changes()
    assert home.read_bytes()==before[0]
    print('PASS  Ctrl+Shift+H, partial page match, Tab, heading filter and Enter produce a native undoable link')
    assert choose('Noise Physics#nonexistent',cancel=True)
    assert home.read_bytes()==before[0] and not main.get_modified()
    print('PASS  Escape cancels an empty search without writing anything')
    move(10,110,210)
    hover(tv,'Noise Physics#shot-noise')
    s.controller.popup_activated()
    child=c.preview.textview
    child.grab_focus()
    b=child.get_buffer()
    b.place_cursor(b.get_iter_at_line(3))
    assert choose('#read')[2]=='#read-noise'
    assert c.window.get_focus() is child and s.editor.folds.model.zoom.root.line==2
    assert s.controller.request_close()
    process(320)
    assert '[[#read-noise|Read noise]]' in other.read_text() and home.read_bytes()==before[0]
    print('PASS  Popup autocomplete inserts into the source section, restoring focus and preserving Home')
    move(10,110,200)
    tv.grab_focus()
    main.select_range(main.get_iter_at_line_offset(6,3),main.get_iter_at_line_offset(6,10))
    assert choose('noise phy','shot')[2]=='Noise Physics#shot-noise'
    c.host.save_changes()
    assert '[[Noise Physics#shot-noise|unsaved]]' in home.read_text(),home.read_text()
    print('PASS  Selected text becomes the visible link label')
    key(Gdk.KEY_z,ctrl)
    c.host.save_changes()
    assert home.read_bytes()==before[0], "selected label undo needs saving"
    g.PluginManager.remove_plugin('zimfold')
    process(320)
    move(10,110,200)
    hover(tv,'Noise Physics#shot-noise')
    assert s.editor.folds is None and s.editor.anchor_note=='unscoped'
    assert c.preview.textview.get_buffer().get_insert_iter().get_line()==2
    assert s.controller.request_close()
    print('PASS  Standalone HoverEdit scrolls to the requested heading without ZimFold')
    c.window.close()
    process(230)
    assert not g.DIALOGS,g.DIALOGS


if __name__=='__main__':
    try: run()
    finally:
        lib.XCloseDisplay(display)
        g.shutil.rmtree(g.TMP, ignore_errors=True)
