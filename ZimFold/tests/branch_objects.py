"""Use real equation and image objects in a section move."""
import harness as h
from harness import pump
from zim.gui.pageview.serialize import textbuffer_internal_serialize_range as ser
h.pm.load_plugin('equationeditor')
h.launch()
m=h.ext.model
b=m.buf
b.place_cursor(b.get_iter_at_line(16))
otype=h.pm.insertedobjects['image+equation']
def equation(d):
    assert type(d).__name__=='ImageGeneratorDialog'
    eb=d.textview.get_buffer()
    eb.set_text('E=mc^2')
    eb.set_modified(True)
    assert d.do_response_ok() is not False
    d.destroy()
h.zim.gui.widgets.TEST_MODE_RUN_CB=equation
model=otype.new_model_interactive(h.pv,h.nb,h.pv.page)
h.pv.insert_object_model(otype,model)
h.zim.gui.widgets.TEST_MODE_RUN_CB=h.handle
pump(350)
assets=[h.folder/'Home'/('equation.'+kind) for kind in ('png','tex')]
image=h.folder/'Home'/'reference.png'
image.write_bytes(assets[0].read_bytes())
b.place_cursor(b.get_iter_at_line(13))
b.insert_image_at_cursor(None, './reference.png')
pump(310)
h.pv.save_changes()
files=assets+[image]
original=[f.read_bytes() for f in files]
before=ser(b,*b.get_bounds())
m.toggle(14)
b.place_cursor(b.get_iter_at_line(11))
assert m.editor.apply(h.ext,'up')
pump(320)
assert m.items[1].title=='Noise sources' and m.items[1].line==3
assert set(m.marks)=={6}
after=ser(b,*b.get_bounds())
assert len(list(b.list_objectanchors()))>=2
print('PASS  An equation and PNG move with a section and its nested fold')
h.pv.undo()
pump(240)
# Zim normalizes an optional empty token on an inline equation during replay.
assert before.to_xml()==ser(b,*b.get_bounds()).to_xml() and set(m.marks)=={14}
h.pv.redo()
pump(240)
assert after==ser(b,*b.get_bounds()) and set(m.marks)=={6}
print('PASS  Native undo and redo restore the full rich content and fold positions')
h.pv.save_changes()
doc=(h.folder/'Home.txt').read_text()
assert doc.index('Noise sources') < doc.index('reference.png') < doc.index('equation.png') < doc.index('Pixel architecture')
assert doc.count('equation.png')==1 and doc.count('reference.png')==1
assert original==[f.read_bytes() for f in files]
print('PASS  Saving preserves both image references and exact PNG and TeX bytes')
h.win.close()
pump()
assert not h.dialogs
