"""Standalone rendering tests for live changes, long sources and the reference cap."""
import gui_integration as g
import shutil
from pathlib import Path
from zim.notebook import Path as ZPath
from gi.repository import Gtk,GLib
header='Content-Type: text/x-zim-wiki\nWiki-Format: zim 0.6\n\n'
def write(name,content):
    Path(g.page_file(name)).write_text(header+content,encoding='utf-8')

write('Target','====== Target ======\n===== Signal =====\nSignal scope\n===== Stop =====\nOutside\n')
write('Long','====== Long ======\n'+'Long text. '*700+'\n')
write('Oversized','plain text here\n'*18000+'\n')
write('Home','====== Home ======\n↳ [[Target#signal|Watch]]\n↳ [[Long]]\n↳ [[Oversized]]\n'
      '↳ [[https://example.org|Example]]\n'+('↳ [[Target]]\n'*27))
write('Editor','====== Editor ======\n===== My heading =====\nOriginal text\n* First\n* Second\n\nLast line\n')

def run():
    ctx=g.Context()
    g.process(530)
    s=ctx.session
    v=s.inline
    b=ctx.host.textview.get_buffer()
    assert len(v.cards)==24 and 4 not in v.cards and not b.get_modified()
    assert 'Open the source' in v.cards[2].body.get_text()
    assert 'too large' in v.cards[3].body.get_text()
    assert 'Signal scope' in v.cards[1].body.get_text()
    assert 'Outside' not in v.cards[1].body.get_text()
    print('PASS  Standalone Zim, 24-card cap, external links ignored, text and file limits enforced')
    ctx.nb.move_page(ZPath('Target'), ZPath('Renamed'),update_links=True)
    g.process(490)
    assert 'Signal scope' in v.cards[1].body.get_text(),v.cards[1].body.get_text()
    assert 'Renamed' in v.cards[1].href,v.cards[1].href
    print('PASS  Native page rename updates references and keeps section boundaries')
    ctx.nb.delete_page(ZPath('Renamed'),update_links=False)
    g.process(460)
    assert 'missing' in v.cards[1].body.get_text(),v.cards[1].body.get_text()
    assert not v.cards[1].open_button.get_sensitive()
    print('PASS  Deleting a source without unlinking produces a missing-source message')
    ctx.window.open_page(ZPath('Editor'))
    g.process(440)
    b=ctx.host.textview.get_buffer()
    from zim.plugins.hoveredit.picker import LinkPicker, choose_link
    def select():
        d=next(x for x in Gtk.Window.list_toplevels() if isinstance(x,LinkPicker))
        d.query.set_text('Long')
        assert d.selected() and d.selected()[2]=='Long'
        d.inline.clicked()
        return False
    for line in (5,3,1):
        b.place_cursor(b.get_iter_at_line(line))
        GLib.timeout_add(130,select)
        assert choose_link(ctx.host,lambda:True)
        g.process(280)
        ctx.host.save_changes()
        saved=g.read('Editor')
        assert '\n↳ [[Long]]\n' in saved,saved
        assert '===== My heading =====' in saved and 'Original text' in saved,saved
        assert '* First' in saved and '* Second' in saved,saved
        ctx.host.undo()
        g.process(240)
        assert not v.cards
    print('PASS  Inserting from a blank, bullet or heading preserves existing content through save and undo')
    ctx.window.close()
    g.process(250)
    assert not g.DIALOGS,g.DIALOGS

if __name__=='__main__':
    try: run()
    finally: shutil.rmtree(g.TMP,ignore_errors=True)
