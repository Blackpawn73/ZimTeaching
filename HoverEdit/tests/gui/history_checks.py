"""Integration checks for history, new pages, saves and nested editors."""
import gui_integration as g
from pathlib import Path

def run():
    c=g.Context()
    before=g.snapshot(g.NB_DIR)
    s=g.nested(c,'Research')
    s.popup.pin_button.clicked()
    assert s.pinned
    g.edit_node(s,'saved before browsing')
    pos=s.editor.pageview.get_cursor_pos()
    assert s.follow('+Unsaved')
    assert s._draft and 'saved before browsing' in g.read('Research')
    assert s.travel(-1) and s.pinned and s.editor.page.name=='Research'
    assert s.editor.pageview.get_cursor_pos()==pos
    assert not Path(g.page_file('Research:Unsaved')).exists()
    assert s.travel(1) and s._draft
    print('PASS  Saving on departure, cursor and pin restoration, untouched draft stays off disk')
    g.edit_node(s,'newly written page')
    assert s.travel(-1)
    assert 'newly written page' in g.read('Research:Unsaved')
    assert s.travel(-1) and not s._draft
    assert s.travel(1)
    assert s.follow('+Image Sensors')
    assert [v.name for v in s.history.visits]==['Research','Research:Image Sensors']
    print('PASS  Created page reopens on wraparound, branching replaces forward visits')
    target=s.target
    assert not s.follow('https://example.org')
    assert not s.follow('Image Sensors')
    assert len(s.history)==2 and s.target is target
    assert s.follow('#overview') and s.target.anchor=='overview'
    assert s.travel(-1) and not s.target.anchor
    assert s.travel(1) and s.target.anchor=='overview'
    print('PASS  External and duplicate links ignored, anchor navigation retained')
    g.edit_node(s,'keep me on error')
    page=s.editor.page
    original=page.source_file.writelines_with_etag
    def fail(*args,**kwargs):
        raise OSError('simulated in-place navigation save failure')
    try:
        page.source_file.writelines_with_etag=fail
        assert not s.travel(-1)
        assert s.editor.page is page and page.modified
        assert s.history.index==2 and len(s.history)==3
        assert s.is_visible()
    finally:
        page.source_file.writelines_with_etag=original
    assert s.travel(-1)
    assert 'keep me on error' in g.read('Research:Image Sensors')
    print('PASS  Simulated save failure blocks Back without losing the edit or moving the history index')
    c.prefs['wrap_history']=False
    assert s.travel(-1)
    assert not s.travel(-1) and not s.popup.back_button.get_sensitive()
    assert s.travel(1) and s.travel(1)
    assert not s.travel(1) and not s.popup.forward_button.get_sensitive()
    assert s.controller.request_close() and len(s.history)==0
    print('PASS  Wrap can be disabled, buttons stop at the two ends and close clears history')
    c.prefs['wrap_history']=True
    s=g.nested(c,'Research','+Image Sensors')
    assert s.follow('Research') and s.popup.placeholder.get_visible()
    assert s.travel(-1) and s.editor.page.name=='Research:Image Sensors'
    assert s.follow(':Large Page') and s.popup.placeholder.get_visible()
    assert s.travel(-1) and s.editor.page.name=='Research:Image Sensors'
    assert c.session.controller.request_close()
    print('PASS  Back returns from a cycle notice and an unloaded large page')
    c.prefs['enable_editing']=False
    s=g.nested(c,'Research')
    assert s.follow('+Image Sensors') and s.editor.pageview.readonly
    assert s.follow('+New') and s.popup.placeholder.get_visible()
    assert s.travel(-1) and s.editor.pageview.readonly
    assert c.session.controller.request_close()
    assert not Path(g.page_file('Research:Image Sensors:New')).exists()
    assert g.snapshot(g.NB_DIR)['Home.txt']==before['Home.txt']
    print('PASS  Read-only history cannot create a note, original main page preserved')
    c.window.close()
    g.process(180)
if __name__=='__main__':
    try:
        run()
    finally:
        g.shutil.rmtree(g.TMP,ignore_errors=True)
