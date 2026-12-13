"""Rich preview interaction in a private X11 server with a disposable notebook."""
import sys, os, shutil, threading, time
from pathlib import Path
import gui_integration as g
from x11_smoke import move, display, lib
from gi.repository import Gdk, Gtk
from zim.notebook import Path as ZPath

demo=Path(__file__).resolve().parents[2]/'HeadingDemo'
root=Path(g.NB_DIR)
def put(name, body):
    (root/(name+'.txt')).write_text('Content-Type: text/x-zim-wiki\nWiki-Format: zim 0.6\n\n'+body,encoding='utf-8')

def ready(v):
    g.process(260)
    end=time.monotonic()+7
    while time.monotonic()<end:
        if not (v.timer or v.reader or v.layout_id or any(c.busy for c in v.cards.values())):
            g.process(80)
            return
        g.process(40)
    raise RuntimeError('preview did not settle')

def run():
    shutil.copytree(demo,root,dirs_exist_ok=True)
    put('Stack','====== Stack ======\n'+'↳ [[Noise Physics#noise-floor|Plot]]\n'*12)
    put('Format','====== Styles ======\n**bold** //italic// __mark__ ~~strike~~ ^{2} _{e} '+ "''code''"+' & <b>literal</b>\n[[Home|Link]]\n')
    put('Bad','====== Bad ======\n{{./equation.png?type=equation}} {{./absent.png|Missing}} {{./bad.png}}\n')
    (root/'Bad').mkdir()
    (root/'Bad'/'bad.png').write_bytes(b'Not a PNG')
    put('Edges','====== Edges ======\n↳ [[Format]]\n↳ [[Bad]]\n')
    put('Parent','====== Parent ======\n↳ [[Noise Physics#shot-noise|Equation]]\n')
    shutil.copytree(os.environ['ZIMFOLD_SOURCE'],Path(g.PLUGIN_DST).parent/'zimfold')
    fold=g.PluginManager.load_plugin('zimfold')
    starting=g.snapshot(g.NB_DIR)
    c=g.Context()
    v=c.session.inline
    c.window.resize(1020,813)
    move(1490,945,320)
    ready(v)
    eq,fig=v.cards.values()
    assert eq.images[0].get_width()==379 and fig.images[0].get_width()==470
    assert not eq.body.get_editable() and not fig.body.get_editable()
    assert eq.body.get_buffer() is not c.host.textview.get_buffer()
    assert '100 electrons' in eq.body.get_text() and 'Noise floor' not in eq.body.get_text()
    assert eq.body.get_buffer().get_start_iter().get_tags()
    assert g.snapshot(g.NB_DIR)==starting
    print('PASS  Source-relative PNG and equation, real GTK formatting, isolated read-only display, original bytes unchanged')
    if os.getenv('HE_CAPTURE'):
        w=c.window.get_window()
        Gdk.pixbuf_get_from_window(w,0,0,w.get_width(),w.get_height()).savev(
            os.path.join(os.environ['HE_CAPTURE'],'HoverEdit-0.8.1-preview.png'),'png',[],[])
    m=fold.models[c.host.textview.get_buffer()]
    original=eq.images[0]
    m.toggle(3)
    ready(v)
    assert not eq.get_mapped() and eq.images is None
    m.expand_all()
    ready(v)
    assert eq.images[0] is original
    print('PASS  Fold releases media and expand reuses a cached thumbnail')
    s=g.nested(c,'Noise Physics#shot-noise')
    buf=s.editor.pageview.textview.get_buffer()
    it=buf.get_iter_at_line(4)
    it.forward_to_line_end()
    buf.insert(it,' Live edit.')
    v.refresh()
    ready(v)
    assert buf.get_modified() and 'Live edit.' in eq.body.get_text(),eq.body.get_text()
    assert eq.images[0] is not None
    s.editor.pageview.save_changes()
    ready(v)
    assert eq.images[0] and 'Live edit.' in eq.body.get_text()
    assert s.controller.request_close()
    assert g.snapshot(g.NB_DIR)['Home.txt']==starting['Home.txt']
    print('PASS  Loaded source retains equation, refresh preserves dirty flag, popup save leaves host untouched')
    s=g.nested(c,'Parent')
    ready(s.child.inline)
    nested=next(iter(s.child.inline.cards.values()))
    assert nested.images and nested.images[0] and nested.get_mapped()
    assert s.controller.request_close()
    print('PASS  Nested popup renders its own source-relative equation')
    def go(name):
        c.window.open_page(ZPath(name))
        ready(v)
    go('Edges')
    plain,bad=v.cards.values()
    assert '<b>literal</b>' in plain.body.get_text()
    markup=plain.body.get_label()
    for part in ('<i>', '<s>', '<sup>', '<sub>', '<tt>', '<span', '<u>', '&lt;b&gt;', '&amp;'):
        assert part in markup,(part,markup)
    assert bad.body.get_text().count('unavailable')==3,bad.body.get_text()
    from zim.plugins.hoveredit.media import _local
    for src in ('https://example.org/a.png','file:///c:/a.png','C:/tmp/a.png','//host/f.png','../../outside.png'):
        assert _local(str(root),str(root/'Bad'),src) is None
    print('PASS  Inline styles, escaped markup, missing equation, corrupt image and out-of-notebook paths')
    go('Stack')
    cards=list(v.cards.values())
    assert cards[0].images and not cards[-1].images
    a=c.host.textview.get_vadjustment()
    a.set_value(a.get_upper()-a.get_page_size())
    ready(v)
    assert cards[-1].images and not cards[0].images
    assert cards[-1].images[0] is cards[-2].images[0]
    print('PASS  Scrolling releases distant images and shares thumbnails between duplicate references')
    shutil.copyfile(root/'Noise_Physics'/'equation.png',root/'Noise_Physics'/'noise.png')
    v.refresh()
    ready(v)
    assert cards[-1].images[0].get_width()==379
    print('PASS  Manual refresh detects an attachment replaced without changing its link')
    from zim.plugins.hoveredit.media import WORKER
    gate=threading.Event()
    WORKER.submit(gate.wait, 6)
    v.refresh()
    g.process(240)
    assert any(k.busy for k in cards)
    c.window.open_page(ZPath('Format'))
    gate.set()
    ready(v)
    assert not v.cards and not c.host.textview.get_buffer().get_modified()
    print('PASS  Switching away during a pending load discards stale results')
    go('Home')
    assert all(card.images for card in v.cards.values())
    g.PluginManager.remove_plugin('hoveredit')
    g.process(250)
    assert not v.cards and g.snapshot(g.NB_DIR)['Home.txt']==starting['Home.txt']
    print('PASS  Disabling the plugin restores the original native links without a write')
    c.window.close()
    g.process(150)
    assert not g.DIALOGS,g.DIALOGS

if __name__=='__main__':
    try: run()
    finally:
        lib.XCloseDisplay(display)
        shutil.rmtree(g.TMP,ignore_errors=True)
