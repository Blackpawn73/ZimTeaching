"""Integration with Zim and ZimSlides on isolated X11. Test the actual archives."""
import os,shutil,tempfile,zipfile,sys,time
from pathlib import Path
import gui_integration as g
from x11_smoke import move,link,process,click,key,Gdk,Gtk
from unittest.mock import patch
dst=Path(g.NB_DIR)
base=Path(__file__).resolve().parents[2]
shutil.copytree(os.environ['ZIMSLIDES_SOURCE'],Path(g.PLUGIN_DST).parent/'zimslides')
shutil.rmtree(g.PLUGIN_DST)
with zipfile.ZipFile(base.parent/'dist'/'HoverEdit-0.11.3-plugin-only.zip') as archive:
    archive.extractall(Path(g.PLUGIN_DST).parent)
with zipfile.ZipFile(base.parent/'dist'/('ZimTeachingDemos-'+(base.parent/'VERSION').read_text().strip()+'.zip')) as archive:
    archive.extractall(g.TMP)
shutil.copytree(Path(g.TMP)/'LectureLab',dst,dirs_exist_ok=True)
URL='https://github.com/Blackpawn73/ZimTeaching'
def hover(s,target):
    move(1150,770,190)
    move(*link(s.host.textview,target),460)
    assert s.is_visible() and s.attachment,(target,s.controller.state)
    return s.attachment
def shot(widget,f):
    if not os.environ.get('SHOTS'):return
    process(170)
    w=widget.get_window()
    pix=Gdk.pixbuf_get_from_window(w,0,0,w.get_width(),w.get_height())
    pix.savev(os.environ['SHOTS']+'/'+f+'.png','png',[],[])
def until(fn,seconds=15):
    end=time.monotonic()+seconds
    while not fn() and time.monotonic()<end:process(50)
    assert fn(),'time out in '+str(fn)
def run():
    ctx=g.Context()
    s=ctx.session
    ctx.prefs['hover_delay_ms']=110
    before=g.snapshot(g.NB_DIR)
    from zim.plugins.hoveredit import webdata as web, filedata as fd,deckpreview
    source=b'<html><head><meta property="og:title" content="Photon &amp; electron detection"><meta property="og:image" content="/images/figure.png"><meta name="description" content="Read the photon counting example."></head><script>window.alert("never")</script></html>'
    def response(url,limit):
        if '.png' in url:return 200,{'content-type':'image/png'},(dst/'Home/noise.png').read_bytes()
        return 200,{'content-type':'text/html'},source
    host=ctx.host.textview
    host.grab_focus()
    with patch.object(web,'download',side_effect=response) as get:
        v=hover(s,URL)
        assert not get.called and ctx.window.get_focus() is host
        shot(s.popup.popover,'asksite')
        v.button.clicked()
        until(lambda:v.job is None)
        assert get.call_count==2 and v.cache[URL].image and 'Photon & electron' in v.cache[URL].title,v.status
        shot(s.popup.popover,'site')
        s.controller.request_close()
        v=hover(s,URL)
        assert get.call_count==2 and v.cache.get(URL)
        print('PASS explicit click only, same-site thumbnail, title, description and cached repeat',flush=True)
        s.controller.request_close()
        ctx.prefs['web_cards']=False
        ctx.hover(URL,230)
        assert not s.is_visible()
        ctx.prefs['web_cards']=True
    v=hover(s,'./photons.pptx#slide=2')
    assert v.allow_button and v.job is None
    v.allow_button.clicked()
    until(lambda:v.job is None,50)
    assert v.result and v.result.page==2 and v.result.kind=='pdf',(v.status,v.result)
    shot(s.popup.popover,'slide2')
    v.next.clicked()
    until(lambda:v.job is None)
    assert v.result.page==3 and not v.next.get_sensitive()
    s.controller.request_close()
    print('PASS trusted local PPTX conversion, slide 2 and next to 3',flush=True)
    from zim.plugins.hoveredit import HoverEditPageViewExtension
    ext=g.find_extension(ctx.host,HoverEditPageViewExtension)
    ext.hoveredit_prepare()
    process(270)
    d=s._prepare_dialog
    assert d
    print([(h,k,t.get_active())for h,k,_,t,_ in d.rows],flush=True)
    assert len(d.rows)==8
    for h,k,local,b,label in d.rows:
        if k in ('PPTX','WEB'):
            assert not b.get_active()
            b.set_active(True)
    with patch.object(web,'download',side_effect=response):
        d.go.clicked()
        until(lambda:d.go.get_sensitive())
        print('outcome',d.note.get_text(),flush=True)
        shot(d,'prepare')
        assert d.count==8 and d.errors==1 and not d.partial
    d.close_btn.clicked()
    process(200)
    assert not s._prepare_dialog
    # Evict rendered pages, leave only the compressed prepared cache.
    fc=fd.shared(s)[True]
    fc.items.clear()
    fc.cost=0
    g.PluginManager.load_plugin('zimslides')
    from zim.plugins.zimslides import SlidesExtension
    ext=g.find_extension(ctx.host,SlidesExtension)
    ext.present_slides()
    process(500)
    ss=ext.showing.hover
    with patch.object(web,'download',side_effect=AssertionError) as get,patch.object(deckpreview,'pdf',side_effect=AssertionError) as render,patch.object(fd,'pdf',side_effect=AssertionError) as pdf:
        v=hover(ss,'./photons.pptx#slide=2')
        assert v.result and v.result.kind=='pdf' and v.page==2 and not render.called
        ss.controller.request_close()
        v=hover(ss,'./lesson.pdf#page=2')
        assert v.result and v.page==2 and not pdf.called
        ss.controller.request_close()
        w=hover(ss,URL)
        assert w.cache.get(URL) and not get.called
        shot(ss.popup.popover,'slidecard')
        ss.controller.request_close()
    print('PASS prepared web/PPTX/PDF in ZimSlides with network and rendering disabled',flush=True)
    ext.showing.destroy()
    process(250)
    assert before==g.snapshot(g.NB_DIR)
    ctx.window.close()
    process(90)
try:run()
finally:shutil.rmtree(g.TMP,ignore_errors=True)
