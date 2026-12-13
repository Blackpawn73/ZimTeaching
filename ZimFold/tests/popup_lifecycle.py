"""Integration with HoverEdit. Use temporary folders and a dedicated display."""
import gc,sys,weakref
import harness as h
from harness import pump
from zim.gui.mainwindow import PageWindow


def run():
    h.launch()
    s=h.find_extension(h.pv,sys.modules['zim.plugins.hoveredit'].HoverEditPageViewExtension).session
    s.plugin.preferences['hover_delay_ms']=60
    s.plugin.preferences['dismiss_delay_ms']=8000
    def open_popup():
        h.tv.emit('link-enter',{'href':'Lists'})
        pump(200)
        assert s.is_visible() and s.editor.page.name=='Lists'
        return s.editor.folds
    page=h.folder/'Lists.txt'
    initial=page.read_bytes()
    s.plugin.preferences['enable_editing']=False
    f=open_popup()
    assert s.editor.pageview.readonly
    f.invoke('zimfold_lists')
    assert len(f.model.marks)==7
    assert s.controller.request_close()
    assert page.read_bytes()==initial
    print('PASS  Read-only previews can fold without writing the note')
    s.plugin.preferences['enable_editing']=True
    w=PageWindow(h.nb,h.nb.get_page(h.PagePath('Lists')),h.win.navigation)
    h.Gtk.Window.show_all(w)
    pump(370)
    m=h.extension(w.pageview).model
    b=m.buf
    b.select_range(b.get_iter_at_line(1),b.get_iter_at_line(2))
    bounds=[i.get_offset() for i in b.get_selection_bounds()]
    marks=set(m.marks)
    assert open_popup() is None and s.editor.pageview.readonly
    assert s.controller.request_close()
    assert set(m.marks)==marks
    assert [i.get_offset() for i in b.get_selection_bounds()]==bounds
    w.close()
    pump()
    print('PASS  A preview shared with another window leaves its folds and selection intact')
    f=open_popup()
    assert len(f.model.marks)==7
    f.invoke('zimfold_expand')
    assert s.follow('Missing Draft')
    assert s._draft and s.editor.folds
    assert s.travel(-1)
    assert s.editor.folds and not s.editor.folds.model.marks
    assert not (h.folder/'Missing_Draft.txt').exists()
    assert s.controller.request_close()
    print('PASS  Visiting a missing page and returning leaves no draft file')
    refs=[]
    for i in range(12):
        f=open_popup()
        refs.append(weakref.ref(f))
        f.model.toggle(5)
        assert s.controller.request_close()
        assert len(h.ext.plugin.models)==1
        del f
        pump(55)
    gc.collect()
    assert not any(r() for r in refs),sum(r() is not None for r in refs)
    assert page.read_bytes()==initial
    print('PASS  Twelve open, fold and close cycles release all popup controls and preserve source bytes')
    f=open_popup()
    f.model.toggle(5)
    b=f.model.buf
    b.insert(b.get_end_iter(),'Popup saved on disable.\n')
    pump(130)
    h.pm.remove_plugin('hoveredit')
    pump(250)
    assert f.dead and f.model is None and len(h.ext.plugin.models)==1
    assert 'Popup saved on disable.' in page.read_text() and 'Keep the source stable' in page.read_text()
    print('PASS  Disabling HoverEdit saves an active edit, keeps hidden text and releases its model')
    h.win.close()
    pump(150)
    assert not h.dialogs
if __name__=='__main__': run()
