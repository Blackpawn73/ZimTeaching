"""XTest end-to-end integration. Requires HoverEdit 0.6, latex and dvipng."""
import sys
import pointer as p
from pointer import h, Gtk, Gdk, key, ctrl, shift, move, process, click


def hover(tv, name, same=False):
    buf=tv.get_buffer()
    it=buf.get_start_iter()
    while not it.is_end() and (buf.get_link_data(it) or {}).get('href')!=name:
        it.forward_char()
    assert not it.is_end(),name
    it.forward_chars(2)
    tv.scroll_to_iter(it,.05,False,0,0)
    process(240)
    r=tv.get_iter_location(it)
    t=Gtk.TextWindowType.TEXT
    x,y=tv.buffer_to_window_coords(t,r.x,r.y)
    _,wx,wy=tv.get_window(t).get_origin()
    def hold(down):
        p.xt.XTestFakeKeyEvent(p.display,p.lib.XKeysymToKeycode(p.display,ctrl),int(down),0)
        p.flush(60)
    if same: hold(True)
    try:
        move(wx+x+2,wy+y+r.height//2,40)
        move(wx+x+3,wy+y+r.height//2,820)
    finally:
        if same: hold(False)


def button(level,title):
    folds=level.editor.folds
    assert folds and not folds.dead and level.is_visible()
    btn=next(b for b in folds.pool if b.get_mapped() and b.fold_key[0].title==title)
    _,x,y=btn.get_window().get_origin()
    a=btn.get_allocation()
    if not btn.get_has_window():
        x+=a.x
        y+=a.y
    move(x+a.width//2,y+a.height//2)
    click()
    process(210)


def marks(level):
    return set(level.editor.folds.model.marks)


def run():
    home=h.folder/'Home.txt'
    lists=h.folder/'Lists.txt'
    home.write_text(home.read_text().replace('Click an arrow', '[[Lists]]   Click an arrow'))
    lists.write_text(lists.read_text().replace('Click a blue arrow to fold a branch. Click a checkbox to change its status.', 'See [[Measurement Plan]] for details.'))
    original={f:f.read_bytes() for f in h.folder.glob('*.txt')}
    h.pm.load_plugin('equationeditor')
    h.launch()
    h.win.resize(1270,860)
    process(300)
    s=h.find_extension(h.pv,sys.modules['zim.plugins.hoveredit'].HoverEditPageViewExtension).session
    h.ext.model.toggle(3)
    process()
    source=set(h.ext.model.marks)
    hover(h.tv,'Lists')
    assert s.is_visible() and s.editor.folds and h.win.get_focus() is h.tv
    tv=s.editor.pageview.textview
    button(s,'Illumination')
    assert marks(s)=={5} and set(h.ext.model.marks)==source
    assert h.win.get_focus() is tv
    button(s,'Camera setup')
    assert marks(s)=={4,5}
    print('PASS  Pointer hover opens a popup with working list buttons and only clicking takes focus')
    key(Gdk.KEY_F7,ctrl,shift)
    assert len(marks(s))==10 and set(h.ext.model.marks)==source,marks(s)
    key(Gdk.KEY_F8,ctrl,shift)
    assert not marks(s) and set(h.ext.model.marks)==source
    tv.get_buffer().place_cursor(tv.get_buffer().get_iter_at_line(5))
    key(Gdk.KEY_space,ctrl,shift)
    assert marks(s)=={5},marks(s)
    path='<Actions>/ZimFoldPageViewExtension/zimfold_toggle'
    assert Gtk.AccelMap.change_entry(path,Gdk.KEY_y,Gdk.ModifierType.CONTROL_MASK,True)
    process(180)
    key(Gdk.KEY_y,ctrl)
    assert not marks(s)
    key(Gdk.KEY_y,ctrl)
    assert marks(s)=={5} and set(h.ext.model.marks)==source
    print('PASS  Collapse, expand, toggle and a live shortcut remap affect only the focused popup')
    hover(tv,'Measurement Plan')
    c=s.child
    assert c.is_visible() and c.editor.folds
    button(c,'Dark frames')
    assert marks(c)=={2} and marks(s)=={5}
    key(Gdk.KEY_F7,ctrl,shift)
    assert marks(c)=={2,6} and marks(s)=={5} and set(h.ext.model.marks)==source
    key(Gdk.KEY_Escape)
    assert not c.is_visible() and c.editor.folds is None and h.win.get_focus() is tv
    print('PASS  Nested fold keyboard and mouse controls are isolated, Esc returns to the parent')
    hover(tv,'Measurement Plan',True)
    assert s.editor.page.name=='Measurement Plan' and marks(s)=={2,6},marks(s)
    assert Gtk.AccelMap.change_entry('<Actions>/MainWindow/open_page_back',Gdk.KEY_BackSpace,Gdk.ModifierType.MOD1_MASK,True)
    process(150)
    key(Gdk.KEY_BackSpace,Gdk.KEY_Alt_L)
    assert s.editor.page.name=='Lists' and marks(s)=={5}
    assert set(h.ext.model.marks)==source
    print('PASS  Ctrl+hover and custom Alt+Backspace restore independent per-page folds')
    key(Gdk.KEY_Escape)
    assert len(h.ext.plugin.models)==1 and s.editor.folds is None
    assert all(f.read_bytes()==data for f,data in original.items())
    print('PASS  Closing releases popup buffers and folding alone changes no notebook files')
    move(40,90)
    hover(h.tv,'Lists')
    assert marks(s)=={5}
    button(s,'Camera setup')
    assert marks(s)=={4,5}
    h.pm.remove_plugin('zimfold')
    process(240)
    assert s.is_visible() and s.editor.folds is None
    h.pm.load_plugin('zimfold')
    process(300)
    h.ext=h.extension(h.pv)
    assert marks(s)=={4,5} and set(h.ext.model.marks)==source
    print('PASS  Disable and re-enable ZimFold while HoverEdit stays open')
    assert Gtk.AccelMap.change_entry('<Actions>/inserted_objects/insert_image+equation',Gdk.KEY_e,Gdk.ModifierType.CONTROL_MASK,True)
    process(130)
    seen=[]
    def render(dialog):
        seen.append(type(dialog).__name__)
        if seen[-1]=='ImageGeneratorDialog':
            b=dialog.textview.get_buffer()
            b.set_text('E=mc^2')
            b.set_modified(True)
            assert dialog.do_response_ok() is not False
        dialog.destroy()
    h.zim.gui.widgets.TEST_MODE_RUN_CB=render
    tv.grab_focus()
    b=tv.get_buffer()
    b.place_cursor(b.get_iter_at_line(2))
    key(Gdk.KEY_e,ctrl)
    h.zim.gui.widgets.TEST_MODE_RUN_CB=h.handle
    assert seen==['ImageGeneratorDialog'],seen
    assert s.controller.request_close()
    process(300)
    assert 'equation.png' in lists.read_text()
    assert (h.folder/'Lists'/'equation.tex').read_text().strip()=='E=mc^2'
    assert (h.folder/'Lists'/'equation.png').read_bytes().startswith(b'\x89PNG')
    assert 'Fix the exposure time' in lists.read_text() and home.read_bytes()==original[home]
    print('PASS  Ctrl+E renders an equation in the popup and preserves folded list content')
    h.win.open_page(h.PagePath('Lists'))
    process(300)
    assert {s.title for s in h.ext.model.items if s.line in h.ext.model.marks}=={'Camera setup','Illumination'}
    print('PASS  Opening the page in the main window restores its popup folds')
    h.win.close()
    process(150)
    assert not h.dialogs
if __name__=='__main__':
    try: run()
    finally: p.lib.XCloseDisplay(p.display)
