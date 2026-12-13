"""Hit-test visible text immediately after folding and recheck after scrolling."""
import harness as h
from harness import folder,PagePath,pump
from zim.gui.mainwindow import PageWindow

def hit(tv):
    rect=tv.get_visible_rect()
    for y in range(rect.y,rect.y+rect.height+10,4):
        for x in (4,450,900):
            tv.get_iter_at_location(x,y)

def run():
    (folder/'Tail.txt').write_text('Content-Type: text/x-zim-wiki\nWiki-Format: zim 0.6\n\n====== Title ======\n===== First =====\nfull line\n===== Last =====\nunterminated final line',encoding='utf-8')
    (folder/'Long.txt').write_text('Content-Type: text/x-zim-wiki\nWiki-Format: zim 0.6\n\n====== Title ======\n'+''.join('===== Heading %d =====\nSome test text λ\nMore text\n' % i for i in range(240)),encoding='utf-8')
    h.launch()
    m=h.ext.model
    orig=m.buf.get_parsetree().tostring()
    for i in range(30):
        m.toggle(11)
        hit(h.tv)
        if i%10==0:
            w=PageWindow(h.nb,h.pv.page,h.win.navigation)
            h.Gtk.Window.show_all(w)
            pump(125)
            hit(w.pageview.textview)
            w.close()
            pump(100)
        m.expand_all()
        hit(h.tv)
        m.collapse_all()
        hit(h.tv)
        m.expand_all()
        pump(22)
    assert m.buf.get_parsetree().tostring()==orig
    print('PASS  Repeated hit tests, immediate second windows and 30 folding cycles')
    h.win.open_page(PagePath('Tail'))
    pump()
    m=h.ext.model
    m.collapse_all()
    hit(h.tv)
    pump()
    hit(h.tv)
    assert 'unterminated' not in h.visible()
    m.expand_all()
    assert 'unterminated final line' in h.visible()
    print('PASS  A final section with no trailing newline folds and reopens')
    h.win.open_page(PagePath('Long'))
    pump(350)
    m=h.ext.model
    assert len(m.items)==241,len(m.items)
    for i in range(5):
        a=h.tv.get_vadjustment()
        a.set_value((a.get_upper()-a.get_page_size())*i/4.)
        pump(180)
        m.collapse_all()
        hit(h.tv)
        pump(130)
        hit(h.tv)
        m.expand_all()
        pump(130)
    assert not h.pv.page.modified
    print('PASS  240-section notebook page, scrolling and folding at five positions')
    h.win.close()
    pump()
if __name__=='__main__': run()
