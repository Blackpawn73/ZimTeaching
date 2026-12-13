"""Integration with Zim 0.77.2 and ZimFold. Use an isolated X11 server."""
from heading_search_x11 import *
from nested_x11 import text
from zim.notebook import Path as ZPath
from zim.plugins import find_extension

write('Home', '''====== Detector notes ======
Chapter 3   ·   Image sensors

===== Photon statistics =====
A short example for the lecture.

===== Lab notes =====
↳ [[Noise Physics#read-noise|Read noise]]
Compare the measurements with the predicted noise floor.
'''+ '\n' * 40)
write('Noise Physics', '''====== Noise Physics ======
Introduction outside the section.
===== Shot noise =====
{{id: shot-ref}}
Photon arrivals follow Poisson statistics in this model.
==== Worked example ====
With 100 detected electrons on average, the RMS shot noise is 10 electrons.
===== Read noise =====
Measure the dark signal in a series of short exposures.
* Subtract the mean of each pixel.
* Compute the standard deviation across frames.
===== Other =====
↳ [[Home#lab-notes|Return]]
''')
write('Edges', '''====== Edges ======
↳ [[Noise Physics#shot-ref|Stable]]
↳ [[Noise Physics#gone|Gone]]
↳ [[Nowhere]]
↳ [[Edges]]
↳ [[#local|Local]]
↳ [[Noise Physics]]
↳ [[Noise Physics#shot-ref|Again]]
↳ [[Noise Physics]] ordinary text
===== Local =====
Literal <b> & text.
''')

def capture(ctx):
    if os.getenv('HE_CAPTURE'):
        w=ctx.window.get_window()
        Gdk.pixbuf_get_from_window(w,0,0,w.get_width(),w.get_height()).savev(
            os.path.join(os.environ['HE_CAPTURE'],'HoverEdit-0.8.0-preview.png'),'png',[],[])

def run():
    shutil.copytree(os.environ['ZIMFOLD_SOURCE'],Path(g.PLUGIN_DST).parent/'zimfold',
                    ignore=shutil.ignore_patterns('__pycache__'))
    fold=g.PluginManager.load_plugin('zimfold')
    ctx=g.Context()
    ctx.window.resize(1120,830)
    process(520)
    s=ctx.session
    v=s.inline
    tv=ctx.host.textview
    b=tv.get_buffer()
    start=g.snapshot(g.NB_DIR)
    assert len(v.cards)==1, v.cards
    card=next(iter(v.cards.values()))
    assert 'short exposures' in card.body.get_text(),card.body.get_text()
    assert not b.get_modified() and not ctx.host.page.modified and card.get_mapped()
    print('PASS  Existing reference renders without dirtying the host')
    tv.grab_focus()
    b.place_cursor(b.get_iter_at_line(4))
    old=text(b)
    def insert(d):
        d.query.set_text('##shot noise')
        wait_for(d)
        assert d.selected()[2]=='Noise Physics#shot-ref',tuple(d.selected())
        key(Gdk.KEY_Return,ctrl)
    picker(insert)
    process(380)
    move(1490,945,300)
    capture(ctx)
    assert len(v.cards)==2,(text(b)[:290],v.cards)
    card=v.cards[5]
    assert card.get_mapped()
    body=card.body.get_text()
    assert 'With 100' in body and 'short exposures' not in body and 'Introduction' not in body,body
    assert 'A short example for the lecture.\n↳ Shot noise\n' in text(b),repr(text(b)[:170])
    assert '100 detected' not in text(b)
    ctx.host.save_changes()
    host=g.read('Home')
    assert '↳ [[Noise Physics#shot-ref|Shot noise]]' in host and '100 detected' not in host,host
    assert g.snapshot(g.NB_DIR)['Noise_Physics.txt']==start['Noise_Physics.txt']
    print('PASS  Ctrl+Enter on a nonempty line preserves the line and saves only the marker and native link')
    ctx.host.undo()
    process(340)
    assert text(b)==old and len(v.cards)==1,(text(b)[:180],old[:180],v.cards)
    ctx.host.redo()
    process(330)
    assert len(v.cards)==2
    ctx.host.save_changes()
    assert host==g.read('Home')
    print('PASS  Single undo and redo across save restore the correct number of cards')
    m=fold.models[b]
    m.toggle(3)
    process(380)
    assert not v.cards[5].get_mapped(),v.cards[5].position
    m.expand_all()
    process(340)
    assert v.cards[5].get_mapped()
    m.zoom.focus(next(n for n in range(b.get_line_count()) if b.get_heading(n)[1]=='Lab notes'))
    process(340)
    assert not v.cards[5].get_mapped()
    m.zoom.exit(source='test')
    process(340)
    assert v.cards[5].get_mapped()
    print('PASS  ZimFold collapse, expand, zoom and full page hide and restore cards')
    ctx.window.resize(830,610)
    process(420)
    tv.get_vadjustment().set_value(125)
    process(360)
    for n,c in v.cards.items():
        y,height=tv.get_line_yrange(b.get_iter_at_line(n))
        _,want=tv.buffer_to_window_coords(Gtk.TextWindowType.TEXT,0,y+height-164+5)
        assert abs(c.get_allocation().y-want)<=2,(n,c.get_allocation().y,want)
        assert c.get_allocation().width < tv.get_visible_rect().width
    print('PASS  Alignment tracks scrolling and narrow window resize')
    tv.get_vadjustment().set_value(0)
    process(320)
    hover(tv, 'Noise Physics#shot-ref')
    assert s.is_visible() and s.editor.page.name=='Noise Physics'
    s.controller.popup_activated()
    t=s.editor.pageview.textview
    z=t.get_buffer()
    it=z.get_iter_at_line(4)
    it.forward_to_line_end()
    z.insert(it,' Updated.')
    assert z.get_modified()
    v.refresh()
    process(220)
    assert z.get_modified() and 'Updated.' in v.cards[5].body.get_text()
    it=z.get_iter_at_line(4)
    it.forward_to_line_end()
    z.insert(it,' Saved.')
    s.editor.pageview.save_changes()
    process(430)
    assert 'Saved.' in v.cards[5].body.get_text(),v.cards[5].body.get_text()
    assert g.read('Home')==host and not b.get_modified()
    print('PASS  Refresh preserves unsaved source state and saving in a hover updates the excerpt only')
    s.editor.folds.model.zoom.exit(source='test')
    process(300)
    assert len(s.child.inline.cards)==1 and next(iter(s.child.inline.cards.values())).get_mapped()
    assert next(iter(s.child.inline.cards.values())).get_allocation().width > 160
    print('PASS  A popup can display an excerpt of the host without recursively rendering more widgets')
    t.grab_focus()
    z.place_cursor(z.get_iter_at_line(4))
    def nested(d):
        d.query.set_text('Home#lab-notes')
        assert d.selected() and d.selected()[2]=='Home#lab-notes'
        d.inline.clicked()
    picker(nested)
    process(330)
    assert len(s.child.inline.cards)==2,s.child.inline.cards
    assert g.read('Home')==host
    s.controller.request_close()
    process(240)
    assert not s.child.inline.cards
    assert g.read('Noise Physics').count('↳ [[Home#lab-notes')==2,g.read('Noise Physics')
    print('PASS  Insert inline button in an editable popup changes only its own page')
    ctx.window.open_page(ZPath('Edges'))
    process(480)
    assert len(v.cards)==7,v.cards
    body=lambda i: v.cards[i].body.get_text()
    assert 'With 100' in body(1) and body(1)==body(7),body(1)
    assert 'not found' in body(2) and 'missing' in body(3) and 'current page' in body(4)
    assert 'Literal <b> & text.' in body(5),body(5)
    assert 'short exposures' in body(6) and 'Return' in body(6)
    assert not Path(g.page_file('Nowhere')).exists()
    print('PASS  Explicit, missing, repeated, whole-page and same-page references, no phantom file')
    v.cards[1].open_button.clicked()
    process(430)
    assert ctx.host.page.name=='Noise Physics',ctx.host.page
    ctx.window.open_page(ZPath('Home'))
    process(390)
    print('PASS  Open source button navigates to the correct page')
    b=tv.get_buffer()
    before=g.snapshot(g.NB_DIR)
    tag=v.tag
    g.PluginManager.remove_plugin('hoveredit')
    process(400)
    assert not v.cards and tv.get_line_yrange(b.get_iter_at_line(5))[1]<100
    assert b.get_link_data(b.get_iter_at_offset(b.get_iter_at_line(5).get_offset()+2))['href']=='Noise Physics#shot-ref'
    assert g.snapshot(g.NB_DIR)==before and not b.get_modified()
    g.PluginManager.load_plugin('hoveredit')
    ctx.refresh()
    process(430)
    assert len(ctx.session.inline.cards)==2
    print('PASS  Disabling removes widgets and spacing, retains links and bytes, re-enabling restores previews')
    ctx.window.close()
    process(200)
    assert not g.DIALOGS,g.DIALOGS

if __name__=='__main__':
    try: run()
    finally:
        lib.XCloseDisplay(display)
        shutil.rmtree(g.TMP,ignore_errors=True)
