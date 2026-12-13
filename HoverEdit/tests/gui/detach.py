"""Integration checks with native Zim PageWindow instances and multiple notes."""
import gui_integration as g
from pathlib import Path
from gi.repository import Gtk, Gdk

def detach(node):
    before=set(Gtk.Window.list_toplevels())
    assert node.popup.detach_button.get_visible()
    g.zim.gui.widgets.TEST_MODE=False
    try:
        node.popup.detach_button.clicked()
        g.process(300)
    finally:
        g.zim.gui.widgets.TEST_MODE=True
    created=[w for w in Gtk.Window.list_toplevels() if w not in before and getattr(w,'_hoveredit_detached',False)]
    assert len(created)==1,created
    w=created[0]
    assert w.get_visible() and w.get_resizable()
    assert not node.is_visible()
    return w

def shortcut(w):
    w.pageview.textview.grab_focus()
    g.process(80)
    event=Gdk.Event.new(Gdk.EventType.KEY_PRESS)
    event.window=w.get_window()
    event.keyval=Gdk.KEY_e
    event.state=Gdk.ModifierType.CONTROL_MASK
    event.set_device(w.get_display().get_default_seat().get_keyboard())
    w.emit('key-press-event',event)
    g.process(80)

def run():
    g.PluginManager.load_plugin('tableeditor')
    g.PluginManager.load_plugin('equationeditor')
    c=g.Context()
    assert Gtk.AccelMap.change_entry('<Actions>/inserted_objects/insert_image+equation',Gdk.KEY_e,Gdk.ModifierType.CONTROL_MASK,True)
    before=g.snapshot(g.NB_DIR)
    node=g.nested(c,'Research','+Draft')
    g.edit_node(node,'editing before detach')
    pos=node.editor.pageview.get_cursor_pos()
    a=detach(node)
    assert a.page.name=='Research:Draft' and a.pageview.get_cursor_pos()==pos
    assert 'editing before detach' in g.read(a.page.name)
    assert c.visible() and c.session.editor.page.name=='Research'
    print('PASS  Detach a nested draft with edits and cursor intact, parent remains open')
    b=detach(c.session)
    assert a is not b and a.get_visible() and b.page.name=='Research'
    assert not c.visible() and c.host.page.name=='Home'
    print('PASS  Two separate resizable page windows, original notebook stays on Home')
    b.pageview.textview.get_buffer().insert_at_cursor('independent')
    seen=[]
    def equation(dialog):
        seen.append(type(dialog).__name__)
        if seen[-1]=='ImageGeneratorDialog':
            buf=dialog.textview.get_buffer()
            buf.set_text('x^2')
            buf.set_modified(True)
            assert dialog.do_response_ok() is not False
        dialog.destroy()
    g.zim.gui.widgets.TEST_MODE_RUN_CB=equation
    shortcut(a)
    g.zim.gui.widgets.TEST_MODE_RUN_CB=g.dialog_cb
    assert seen==['ImageGeneratorDialog'],seen
    a.pageview.save_changes()
    assert 'equation.png' in g.read(a.page.name)
    assert (Path(g.NB_DIR)/'Research'/'Draft'/'equation.tex').read_text().strip()=='x^2'
    print('PASS  Ctrl+E renders an equation in the selected detached window')
    n=g.nested(c,'Research')
    assert n.editor.pageview.readonly and not n.popup.detach_button.get_visible()
    assert n.detach_clicked() is None
    assert n.controller.request_close()
    print('PASS  Hovering a detached note does not create another writable editor')
    ext=g.find_extension(b.pageview,c.mod.HoverEditPageViewExtension)
    assert ext and ext.session
    b.pageview.textview.emit('link-enter',{'href':'+Fano Noise'})
    g.process(300)
    hover=ext.session
    assert hover.is_visible() and hover.editor.page.name=='Research:Fano Noise'
    g.edit_node(hover,'from separate window')
    assert hover.controller.request_close()
    assert 'from separate window' in g.read('Research:Fano Noise')
    print('PASS  A detached window can open and edit a further hover')
    a.close()
    b.close()
    g.process(300)
    assert not a.get_visible() and not b.get_visible()
    assert 'independent' in g.read('Research')
    assert 'equation.png' not in g.read('Research')
    assert before['Home.txt']==g.snapshot(g.NB_DIR)['Home.txt']
    assert not c.plugin.is_page_displayed(a.page,c.nb)
    print('PASS  Close saves each page independently and releases the editor')
    node=g.nested(c,'Nowhere At All')
    blank=detach(node)
    blank.close()
    g.process(250)
    assert not Path(g.page_file('Nowhere At All')).exists()
    print('PASS  Detaching and closing an untouched template does not create a file')
    node=g.nested(c,'Formatting')
    g.edit_node(node,'recover after failure')
    page=node.editor.page
    original=page.source_file.writelines_with_etag
    def fail(*args,**kwargs):
        raise OSError('simulated detach write failure')
    try:
        page.source_file.writelines_with_etag=fail
        assert node.detach_clicked() is None
        assert node.is_visible() and page.modified
    finally:
        page.source_file.writelines_with_etag=original
    assert node.controller.request_close()
    assert 'recover after failure' in g.read('Formatting')
    print('PASS  A failed save prevents detaching and keeps the edit available')
    fresh=g.nested(c,'Research','+Draft')
    assert not fresh.editor.pageview.readonly
    final=detach(fresh)
    buf=final.pageview.textview.get_buffer()
    buf.insert_at_cursor('save with owner')
    old=final.page.source_file.writelines_with_etag
    try:
        final.page.source_file.writelines_with_etag=fail
        final.close()
        g.process(220)
        assert final.get_visible() and final.page.modified
    finally:
        final.page.source_file.writelines_with_etag=old
    print('PASS  A failed detached window save blocks closing and leaves edits accessible')
    c.window.close()
    g.process(250)
    assert 'save with owner' in g.read('Research:Draft')
    assert not final.get_visible()
    print('PASS  Closing the notebook saves outstanding detached edits and closes its windows')
if __name__=='__main__':
    try:
        run()
    finally:
        g.shutil.rmtree(g.TMP,ignore_errors=True)
