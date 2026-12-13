"""Notebook-wide heading picker. Run only with a private X11 server."""
from pathlib import Path
import os, shutil, sys, time, traceback
import gui_integration as g
from nested_x11 import key, process, hover, Gdk, lib, display, move
from gi.repository import GLib, Gtk

header = 'Content-Type: text/x-zim-wiki\nWiki-Format: zim 0.6\n\n'
def write(name,content):
    f=Path(g.page_file(name))
    f.parent.mkdir(parents=True,exist_ok=True)
    f.write_text(header+content,encoding='utf-8')

write('Home','====== Home ======\n[[Noise Physics]]\n===== My notes =====\nAn idea.\n\n')
write('Noise Physics','====== Noise Physics ======\n===== Shot noise =====\nPhoton statistics.\n'
      '===== Read noise =====\nElectronics.\n===== Read noise =====\nSecond section.\n')
write('Sensors:Measurements','====== Measurements ======\n===== Shot noise =====\nThe lab.\n'
      '===== Shot noise in the dark =====\nNo stray light.\n')
write('Lecture notes','====== Lecture notes ======\n===== Photon shot noise =====\nLecture.\n'
      '===== Énergie du photon =====\nTest.\n')
write('Shot noise observations','====== Shot noise observations ======\nSome text.\n')
write('Decoy',"====== Decoy ======\n'''\n===== Ghost section =====\n'''\n")
ctrl, shift = Gdk.KEY_Control_L, Gdk.KEY_Shift_L


def wait_for(d):
    until=time.monotonic()+16
    while not d.catalog.done and time.monotonic()<until:
        process(50)
    assert d.catalog.done and not d.catalog.failed,(d.catalog.total,d.catalog.failed)
    process(100)


def picker(run):
    from zim.plugins.hoveredit.picker import LinkPicker
    completed=[]
    def select():
        d=next((d for d in Gtk.Window.list_toplevels() if isinstance(d,LinkPicker)),None)
        if not d:
            return False
        try:
            run(d)
            completed.append(True)
        except Exception:
            traceback.print_exc()
            d.response(Gtk.ResponseType.CANCEL)
        return False
    GLib.timeout_add(200,select)
    key(Gdk.KEY_h,ctrl,shift)
    process(300)
    assert completed


def run():
    shutil.copytree(os.environ['ZIMFOLD_SOURCE'],Path(g.PLUGIN_DST).parent/'zimfold',
                    ignore=shutil.ignore_patterns('__pycache__'))
    g.PluginManager.load_plugin('zimfold')
    ctx=g.Context()
    process(500)
    s=ctx.session
    tv=ctx.host.textview
    b=tv.get_buffer()
    tv.grab_focus()
    b.place_cursor(b.get_end_iter())
    start=g.snapshot(g.NB_DIR)
    def first(d):
        for ch in 'shot noise':
            key(ord(ch))
        wait_for(d)
        matches=[tuple(r) for r in d.store]
        print('Scanned',d.catalog.total,'pages')
        assert [r[4] for r in matches[:2]]==['Noise Physics','Sensors:Measurements'],matches
        assert d.selected()[2]=='Noise Physics#shot-noise'
        assert d.page_column.get_width() >= 185
        assert any(r[0]=='Page' for r in matches)
        print('PASS  Plain typing matches headings on unrelated pages and ranks exact headings above partial page names')
        if os.getenv('HE_CAPTURE'):
            w=d.get_window()
            Gdk.pixbuf_get_from_window(w,0,0,w.get_width(),w.get_height()).savev(
                os.path.join(os.environ['HE_CAPTURE'],'HoverEdit-0.7.1-search.png'),'png',[],[])
        key(Gdk.KEY_Down)
        assert d.selected()[4]=='Sensors:Measurements'
        key(Gdk.KEY_Return)
    picker(first)
    ctx.host.save_changes()
    assert '[[Sensors:Measurements#shot-noise|Shot noise]]' in g.read('Home'),g.read('Home')
    print('PASS  Down and Enter insert the intended same-named section as a native Zim link')
    hover(tv,'Sensors:Measurements#shot-noise')
    f=s.editor.folds
    assert f.model.zoom.root.title=='Shot noise'
    assert 'The lab.' in f.model.buf.get_text(*f.model.buf.get_bounds(),False)
    print('PASS  Hovering the new link zooms to the chosen section')
    s.controller.popup_activated()
    t=s.editor.pageview.textview
    t.grab_focus()
    buf=t.get_buffer()
    it=buf.get_iter_at_line(2); it.forward_to_line_end()
    buf.place_cursor(it)
    def nested(d):
        d.query.set_text('##noise')
        wait_for(d)
        assert all(row[0].startswith('H') for row in d.store)
        assert sum('Read noise' in row[1] for row in d.store)==1
        assert any('first match' in row[1] for row in d.store)
        print('PASS  Heading-only mode excludes page rows and flags duplicate IDs within one page')
        d.query.set_text('lecture photon shot')
        assert d.selected()[2].endswith('Lecture notes#photon-shot-noise')
        d.query.set_text('ÉNERGIE')
        assert d.selected()[3]=='Énergie du photon'
        d.query.set_text('ghost section')
        assert not len(d.store) and not d.ok.get_sensitive()
        print('PASS  Mixed heading and page keywords, Unicode, and verbatim exclusion')
        d.query.set_text('read noi')
        assert d.selected()[3]=='Read noise'
        key(Gdk.KEY_Return)
    picker(nested)
    assert s.controller.request_close()
    process(300)
    assert '[[Noise Physics#read-noise|Read noise]]' in g.read('Sensors:Measurements')
    assert g.snapshot(g.NB_DIR)['Noise_Physics.txt']==start['Noise_Physics.txt']
    print('PASS  Global heading search inserts into the focused popup and preserves the target')
    move(15,150,170)
    tv.grab_focus()
    it=b.get_iter_at_line(2);it.forward_to_line_end()
    b.insert(it,' revised')
    assert b.get_modified()
    def live(d):
        d.query.set_text('notes revised')
        wait_for(d)
        assert d.selected()[2]=='#my-notes-revised'
        assert b.get_modified()
        d.query.set_text('#my no')
        assert d.selected()[2]=='#my-notes-revised'
        d.query.set_text('Noise Physics#shot')
        assert d.selected()[2]=='Noise Physics#shot-noise'
        assert d.page_column.get_width() >= 185
        key(Gdk.KEY_Escape)
    picker(live)
    print('PASS  Live unsaved headings, #current, Page#heading, cancellation and modified state')
    ctx.host.save_changes()
    ctx.window.close()
    process(180)
    assert not g.DIALOGS,g.DIALOGS

if __name__=='__main__':
    try:run()
    finally:
        lib.XCloseDisplay(display)
        shutil.rmtree(g.TMP, ignore_errors=True)
