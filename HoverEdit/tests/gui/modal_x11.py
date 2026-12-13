"""Show a real Zim link dialog in a preview, then hover the inserted link."""
from nested_x11 import (Context, move, key, click, Gdk, process, hover, read,
                        lib, display, shutil, TMP, snapshot, NB_DIR, point)
import gui_integration as g
from gi.repository import GLib, Gtk

def run():
    ctx=Context()
    before=snapshot(NB_DIR)
    s=ctx.session
    hover(ctx.host.textview, 'Research')
    tv=s.editor.pageview.textview
    move(*point(tv,tv.get_buffer().get_iter_at_line(0)))
    click()
    key(Gdk.KEY_End,Gdk.KEY_Control_L)
    key(Gdk.KEY_Return)
    btn=s.popup.insert_button
    x,y=btn.translate_coordinates(ctx.window,0,0)
    _,wx,wy=ctx.window.get_window().get_origin()
    move(x+wx+10,y+wy+9)
    click()
    process(180)
    menu=s._insert_menu
    assert menu.get_mapped()
    key(Gdk.KEY_Home)
    assert menu.get_selected_item().hoveredit_action=='insert_link'
    seen=[]
    def respond():
        for d in Gtk.Window.list_toplevels():
            if type(d).__name__=='InsertLinkDialog' and d.get_mapped():
                seen.append((s.is_visible(),s._inserting))
                d.form['href']='+Sample'
                d.form['text']='Open sample'
                d.response(Gtk.ResponseType.OK)
                return False
        return True
    g.zim.gui.widgets.TEST_MODE=False
    try:
        GLib.timeout_add(180, respond)
        key(Gdk.KEY_Return)
        process(350)
        assert seen==[(True,True)],seen
        assert ctx.visible() and ctx.window.get_focus() is tv
        print('PASS  A real modal link dialog leaves the parent popup visible and restores focus')
        hover(tv,'+Sample')
        child=s.child
        assert child._draft and child.editor.page.name=='Research:Sample'
        ctv=child.editor.pageview.textview
        move(*point(ctv,ctv.get_buffer().get_iter_at_line(0)))
        click()
        key(Gdk.KEY_End,Gdk.KEY_Control_L)
        for k in 'signal':
            key(ord(k))
        key(Gdk.KEY_Escape,Gdk.KEY_Shift_L)
        assert not ctx.visible()
        assert 'signal' in read('Research:Sample') and '+Sample' in read('Research')
        assert snapshot(NB_DIR)['Home.txt']==before['Home.txt']
        print('PASS  Hovering the inserted child, typing and closing both pages preserves Home')
    finally:
        g.zim.gui.widgets.TEST_MODE=True
    ctx.window.close()
    process(180)

if __name__=='__main__':
    try:
        run()
    finally:
        lib.XCloseDisplay(display)
        shutil.rmtree(TMP,ignore_errors=True)
