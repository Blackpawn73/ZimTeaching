"""Run with Zim's equation renderer, latex and dvipng. Optionally add HoverEdit."""
import os,sys
import harness as h
from zim.gui.pageview.find import FindQuery
h.pm.load_plugin('equationeditor')
h.launch()
m=h.ext.model
b=m.buf
m.collapse_all()
b.place_cursor(b.get_start_iter())
assert b.find_next(FindQuery('10,000 electrons'))
h.pump()
assert '10,000 electrons' in h.visible()
assert 3 in m.marks
print('PASS  Find reveals a nested result and leaves an unrelated section folded')
m.expand_all()
b.place_cursor(b.get_iter_at_line(16))
otype=h.pm.insertedobjects['image+equation']
def equation(d):
    assert type(d).__name__=='ImageGeneratorDialog', type(d)
    eb=d.textview.get_buffer()
    eb.set_text('E=mc^2')
    eb.set_modified(True)
    assert d.do_response_ok() is not False
    d.destroy()
h.zim.gui.widgets.TEST_MODE_RUN_CB=equation
model=otype.new_model_interactive(h.pv,h.nb,h.pv.page)
h.pv.insert_object_model(otype,model)
h.zim.gui.widgets.TEST_MODE_RUN_CB=h.handle
h.pump(300)
h.pv.save_changes()
assets=[h.folder/'Home'/('equation.'+kind) for kind in ('png','tex')]
saved=[f.read_bytes() for f in assets]
assert saved[0].startswith(b'\x89PNG') and saved[1].strip()==b'E=mc^2'
m.toggle(14)
h.pump()
assert 'For independent photon' not in h.visible()
b.insert(b.get_iter_at_line(1),'Experiment. ')
h.pump()
h.pv.save_changes()
doc=(h.folder/'Home.txt').read_text()
assert 'Experiment.' in doc and 'equation.png' in doc
assert saved==[f.read_bytes() for f in assets]
assert 14 in m.marks
print('PASS  Native equation creation and save while folded preserve the wiki reference, TeX and PNG')
if os.getenv('HOVEREDIT_SOURCE'):
    he=h.find_extension(h.pv,sys.modules['zim.plugins.hoveredit'].HoverEditPageViewExtension)
    h.tv.emit('link-enter',{'href':'Measurement Plan'})
    h.pump(850)
    s=he.session
    assert s.is_visible()
    s.controller.popup_activated()
    s.editor.pageview.textview.grab_focus()
    child=s.editor.pageview.textview.get_buffer()
    child.insert(child.get_end_iter(),'Added in HoverEdit.\n')
    assert s._can_insert()
    h.zim.gui.widgets.TEST_MODE=False
    try:
        w=s.detach_clicked()
    finally:
        h.zim.gui.widgets.TEST_MODE=True
    assert w
    h.pump(400)
    assert 'Added in HoverEdit.' in (h.folder/'Measurement_Plan.txt').read_text()
    assert 14 in m.marks and (h.folder/'Home.txt').read_text()==doc
    print('PASS  HoverEdit saves a linked page while the source stays folded and unchanged')
    ext=h.extension(w.pageview)
    ext.zimfold_collapse()
    h.pump()
    detached=w.pageview.textview.get_buffer()
    assert 'Capture 100 frames' not in detached.get_text(*detached.get_bounds(),False)
    ext.zimfold_expand()
    h.pump()
    assert 'Capture 100 frames' in detached.get_text(*detached.get_bounds(),False)
    w.close()
    h.pump()
    print('PASS  A page detached from HoverEdit supports native folding and expansion')
assert not h.dialogs, h.dialogs
h.win.close()
h.pump()
