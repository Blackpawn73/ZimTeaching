"""Real Ctrl+hover, Back, Forward and nested popovers on a dedicated Xvfb."""
from nested_x11 import (Context, move, key, click, Gdk, process, hover, read,
                        lib, display, shutil, TMP, snapshot, NB_DIR, point, link)
from x11_smoke import xt,flush
from gi.repository import Gtk

def hold(k, down):
    xt.XTestFakeKeyEvent(display,lib.XKeysymToKeycode(display,k),int(down),0)
    flush(60)

def follow(tv,name,delay=700):
    hold(Gdk.KEY_Control_L,True)
    try:
        x,y=link(tv,name)
        move(x,y,30)
        move(x+1,y,delay)
    finally:
        hold(Gdk.KEY_Control_L,False)

def run():
    ctx=Context()
    orig=snapshot(NB_DIR)
    s=ctx.session
    main=ctx.host.textview
    hover(main,'Research')
    pv=s.editor.pageview
    tv=pv.textview
    pop=s.popup.popover
    def check(name):
        assert ctx.visible() and s.editor.page.name==name,(name,s.editor.page,s.history.visits)
        assert s.editor.pageview is pv and s.popup.popover is pop
        assert not s.child.is_visible() and ctx.host.page.name=='Home'
    follow(tv,'+Image Sensors',45)
    process(520)
    check('Research')
    assert len(s.history)==1
    print('PASS  Releasing Ctrl early cancels the navigation')
    move(*point(tv,tv.get_buffer().get_iter_at_line(0)))
    follow(tv,'+Image Sensors')
    check('Research:Image Sensors')
    assert ctx.window.get_focus() is tv
    assert s.popup.back_button.get_visible()
    print('PASS  Ctrl+hover follows a relative link in the same popup and focuses it')
    follow(tv,'Fano Noise')
    check('Research:Fano Noise')
    assert s.popup.position.get_text()=='3 / 3'
    for page in ('Research:Image Sensors','Research','Research:Fano Noise'):
        key(Gdk.KEY_Left,Gdk.KEY_Alt_L)
        check(page)
    key(Gdk.KEY_Right,Gdk.KEY_Alt_L)
    check('Research')
    print('PASS  Alt+Left traverses the cycle and Alt+Right wraps forward')
    path='<Actions>/MainWindow/open_page_back'
    assert Gtk.AccelMap.change_entry(path,Gdk.KEY_BackSpace,Gdk.ModifierType.MOD1_MASK,True)
    process(120)
    key(Gdk.KEY_BackSpace,Gdk.KEY_Alt_L)
    check('Research:Fano Noise')
    key(Gdk.KEY_Left,Gdk.KEY_Alt_L)
    check('Research:Fano Noise')
    print('PASS  A custom Alt+Backspace binding replaces the default Back key')
    for button,name in ((s.popup.forward_button,'Research'),(s.popup.back_button,'Research:Fano Noise')):
        x,y=button.translate_coordinates(ctx.window,0,0)
        _,wx,wy=ctx.window.get_window().get_origin()
        move(x+wx+10,y+wy+9)
        click()
        process(160)
        check(name)
    print('PASS  Both footer arrow buttons navigate the popup')
    key(Gdk.KEY_Right,Gdk.KEY_Alt_L)
    check('Research')
    hover(tv,'+Image Sensors')
    assert s.child.is_visible() and s.child.editor.page.name=='Research:Image Sensors'
    assert s.editor.page.name=='Research'
    childtv=s.child.editor.pageview.textview
    follow(childtv,'Fano Noise')
    assert s.child.editor.page.name=='Research:Fano Noise'
    assert len(s.child.history)==2 and len(s.history)==3
    key(Gdk.KEY_BackSpace,Gdk.KEY_Alt_L)
    assert s.editor.page.name=='Research' and s.child.editor.page.name=='Research:Image Sensors'
    key(Gdk.KEY_Escape)
    check('Research')
    assert ctx.window.get_focus() is tv
    key(Gdk.KEY_Escape)
    assert not ctx.visible() and not len(s.history)
    print('PASS  Regular hover still nests, child history is independent, Esc clears history')
    assert orig==snapshot(NB_DIR)
    move(40,100)
    ctx.prefs['max_depth']=1
    hover(main,'Research')
    follow(tv,'+Fano Noise')
    check('Research:Fano Noise')
    assert len(s.history)==2
    print('PASS  Ctrl+hover still works at the configured nesting limit')
    key(Gdk.KEY_Escape)
    move(40,100)
    ctx.prefs['max_depth']=4
    ctx.prefs['require_ctrl']=True
    hold(Gdk.KEY_Control_L,True)
    try:
        hover(main,'Research')
    finally:
        hold(Gdk.KEY_Control_L,False)
    check('Research')
    hold(Gdk.KEY_Shift_L,True)
    try:
        follow(tv,'+Image Sensors')
    finally:
        hold(Gdk.KEY_Shift_L,False)
    assert s.child.is_visible() and s.child.editor.page.name=='Research:Image Sensors'
    assert s.editor.page.name=='Research'
    key(Gdk.KEY_Escape)
    check('Research')
    move(*point(tv,tv.get_buffer().get_iter_at_line(0)))
    follow(tv,'+Fano Noise')
    check('Research:Fano Noise')
    print('PASS  With Require Ctrl enabled, Ctrl+Shift nests and Ctrl follows in place')
    key(Gdk.KEY_Escape)
    move(40,100)
    ctx.prefs['require_ctrl']=False
    hover(main,'Research')
    move(*link(tv,'+Image Sensors'),90)
    hold(Gdk.KEY_Control_L,True)
    process(620)
    hold(Gdk.KEY_Control_L,False)
    check('Research:Image Sensors')
    print('PASS  Pressing Ctrl during a pending regular hover redirects the link in place')
    assert orig==snapshot(NB_DIR)
    ctx.window.close()
    process(100)

if __name__=='__main__':
    try:
        run()
    finally:
        lib.XCloseDisplay(display)
        shutil.rmtree(TMP,ignore_errors=True)
