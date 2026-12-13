"""End-to-end stable IDs on a disposable X11 display with ZimFold enabled."""
import sys
import re

# Reproduce the reduced Python runtime reported on Windows. Keep this active
# through both the host and popup actions in this isolated test process.
sys.modules['uuid'] = None
from heading_search_x11 import *
from zim.notebook import Path as ZPath
from zim.plugins import find_extension
from zim.gui.pageview.serialize import textbuffer_internal_insert_at_cursor as paste
from zim.gui.pageview.serialize import textbuffer_internal_serialize_range as copy

write('Home', '====== Home ======\n[[Detector]]\n\n')
write('Detector', '''====== Detector ======
===== Photon model =====
Single **sample** with [[Home]]
* Alpha
* Beta
* Gamma
===== Other =====
Outside.
''')
write('Collisions', '''====== Collisions ======
First {{id: repeated}}
Second {{id: repeated}}
''')
write('Check', '====== Check ======\n↳ [[Collisions#repeated|Duplicate]]\n')

def run():
    shutil.copytree(os.environ['ZIMFOLD_SOURCE'], Path(g.PLUGIN_DST).parent/'zimfold')
    g.PluginManager.load_plugin('zimfold')
    ctx = g.Context()
    from zim.plugins.hoveredit.mark import MarkDialog, mark_block, identify
    from zim.plugins.hoveredit.picker import LinkPicker
    ext = find_extension(ctx.host, ctx.mod.HoverEditPageViewExtension)
    tv = ctx.host.textview
    def go(name):
        ctx.window.open_page(ZPath(name))
        process(450)
        tv.grab_focus()
        return tv.get_buffer()
    def mark(pv, line, action, accept=True):
        buf = pv.textview.get_buffer()
        pv.textview.grab_focus()
        buf.place_cursor(buf.get_iter_at_line(line))
        seen = []
        def respond():
            d = next(d for d in Gtk.Window.list_toplevels() if isinstance(d, MarkDialog))
            seen.append(True)
            d.response(Gtk.ResponseType.OK if accept else Gtk.ResponseType.CANCEL)
            return False
        GLib.timeout_add(130, respond)
        action()
        assert seen
        process(80)
        return identify(buf, line)[1]
    b = go('Detector')
    original = g.read('Detector')
    action = ext.hoveredit_mark_block
    assert not mark(ctx.host, 1, action, False) and not b.get_modified()
    assert not mark_block(ctx.host, lambda: False)
    assert g.read('Detector') == original
    print('PASS  Cancel and invalid editor ownership leave the original clean')
    heading = mark(ctx.host, 1, action)
    assert re.fullmatch(r'he-[0-9a-f]{16}', heading)
    ctx.host.save_changes()
    assert '===== Photon model {{id: '+heading+'}} =====' in g.read('Detector'), g.read('Detector')
    ctx.host.undo()
    ctx.host.save_changes()
    assert g.read('Detector') == original, g.read('Detector')
    ctx.host.redo()
    ctx.host.save_changes()
    assert mark(ctx.host, 1, action) == heading and not b.get_modified()
    print('PASS  Heading ID survives save, undo and redo. Marking twice is idempotent')
    para = mark(ctx.host, 2, action)
    assert para and b.get_modified()
    d = LinkPicker(ctx.host)
    d.query.set_text('#sample')
    assert d.selected()[2] == '#'+para and b.get_modified()
    d.destroy()
    ctx.host.save_changes()
    assert '**sample** with [[Home]] {{id: '+para+'}}' in g.read('Detector'), g.read('Detector')
    print('PASS  Unsaved same-page lookup preserves modified state and an adjacent formatted link round-trips')
    b = go('Home')
    s = g.nested(ctx, 'Detector')
    s.controller.popup_activated()
    bullet = mark(s.editor.pageview, 4, lambda: s.insert_action('hoveredit_mark_block',s.target))
    assert bullet and s.controller.request_close()
    process(320)
    assert '* Beta {{id: '+bullet+'}}' in g.read('Detector'), g.read('Detector')
    assert 'he-' not in g.read('Home')
    print('PASS  Marking a list item from a popup changes only its source')
    assert all(re.fullmatch(r'he-[0-9a-f]{16}', name) for name in (heading, para, bullet))
    assert len({heading, para, bullet}) == 3 and sys.modules['uuid'] is None
    print('PASS  Distinct IDs retain the he- plus 16 hex format with uuid unavailable')
    start = g.read('Detector')
    tv.grab_focus()
    b.place_cursor(b.get_end_iter())
    for term, ident in [('photon model', heading), ('single sample', para), ('beta', bullet)]:
        def choose(d):
            d.query.set_text('@@'+term)
            wait_for(d)
            assert d.selected()[2] == 'Detector#'+ident and d.selected()[5], list(map(tuple,d.store))
            assert 'Stable ID' in d.link.get_text()
            key(Gdk.KEY_Return,ctrl)
        picker(choose)
    ctx.host.save_changes()
    before = g.read('Home')
    assert all('#'+id in before for id in (heading, para, bullet)), before
    assert g.read('Detector') == start
    print('PASS  Ctrl+Shift+H, @@ and Ctrl+Enter create three native links without rewriting their source')
    b = go('Detector')
    with b.user_action:
        a = b.get_iter_at_line(1)
        z = a.copy()
        z.forward_chars(len('Photon model'))
        b.delete(a,z)
        b.insert(a,'Renamed model')
    b.place_cursor(b.get_iter_at_line(4))
    key(Gdk.KEY_Up, Gdk.KEY_Alt_L, shift)
    process(250)
    ctx.host.save_changes()
    assert g.read('Detector').index('Beta') < g.read('Detector').index('Alpha'),g.read('Detector')
    with b.user_action:
        a,z = b.get_line_bounds(2)
        data = copy(b,a,z)
        b.delete(a,z)
        b.place_cursor(b.get_end_iter())
        paste(b,data)
    ctx.host.save_changes()
    saved = g.read('Detector')
    assert saved.index('Single') > saved.index('Outside') and all(saved.count(id)==1 for id in (heading,para,bullet)),saved
    print('PASS  Rename, ZimFold Alt+Shift+Up and moving a rich paragraph preserve all three IDs')
    b = go('Home')
    cards = list(ctx.session.inline.cards.values())
    texts = [card.body.get_text().strip() for card in cards]
    assert len(cards)==3 and 'Renamed model' in texts[0] and 'Outside' not in texts[0],texts
    assert texts[1]=='Single sample with Home' and texts[2]=='• Beta',texts
    assert '<b>sample</b>' in cards[1].body.get_label()
    assert g.read('Home') == before and not b.get_modified()
    print('PASS  Same host links now show the updated section, isolated moved paragraph and reordered bullet')
    s = g.nested(ctx,'Detector#'+heading)
    assert s.editor.folds.model.zoom.root.title.strip()=='Renamed model'
    assert s.controller.request_close()
    process(250)
    s = g.nested(ctx,'Detector#'+bullet)
    assert s.editor.pageview.textview.get_buffer().get_insert_iter().get_line()==2
    assert s.controller.request_close()
    print('PASS  Heading hover zooms on the renamed section and item hover lands on its new line')
    go('Check')
    assert 'Duplicate ID' in next(iter(ctx.session.inline.cards.values())).body.get_text()
    d = LinkPicker(ctx.host)
    d.query.set_text('Collisions#')
    assert all('repeated' not in row[2] for row in d.store)
    d.destroy()
    s = g.nested(ctx,'Collisions#repeated')
    assert s.editor.page is None
    s.controller.request_close()
    print('PASS  Duplicate anchors are excluded from search, block rendering and popup editing')
    ctx.window.close()
    process(220)
    assert not g.DIALOGS,g.DIALOGS

if __name__ == '__main__':
    try: run()
    finally:
        lib.XCloseDisplay(display)
        shutil.rmtree(g.TMP, ignore_errors=True)
