"""Stress repeated edits and simulate a late failure during object insertion."""
import sys
import logging
import harness as h
from harness import pump
from zim.gui.pageview.serialize import textbuffer_internal_serialize_range as ser
h.launch()
h.win.open_page(h.PagePath('Branches'))
pump(220)
mod=sys.modules['zim.plugins.zimfold.edit']
m=h.ext.model
b=m.buf
b.place_cursor(b.get_iter_at_line_offset(5,6))
m.toggle(5)
snap=lambda:ser(b,*b.get_bounds())
before=snap()
real=mod.insert
def broken(buffer, data):
    if buffer is b:
        buffer.emit('begin-insert-tree', False)
        buffer.insert_at_cursor('partial')
        raise RuntimeError('test failure during live insert')
    real(buffer,data)
mod.insert=broken
logging.disable(logging.ERROR)
try:
    assert not m.editor.apply(h.ext,'up')
finally:
    mod.insert=real
    logging.disable(logging.NOTSET)
assert before==snap() and set(m.marks)=={5}
assert not b.undostack.block_count and not b.undostack.undo_count
assert not b.undostack.redo()
print('PASS  A simulated failed live insert rolls back and cannot be replayed')
for i in range(12):
    assert m.editor.apply(h.ext,'up')
    assert set(m.marks)=={4}
    assert m.editor.apply(h.ext,'down')
    assert set(m.marks)=={5}
    assert before==snap()
for i in range(24):
    h.pv.undo()
    assert set(m.marks)==({4} if i%2==0 else {5})
assert before==snap()
for i in range(24):h.pv.redo()
assert before==snap() and set(m.marks)=={5}
print('PASS  Twenty-four moves, undo and redo keep folded content and numbering intact')
b.place_cursor(b.get_iter_at_line_offset(8,4))
assert m.editor.apply(h.ext,'indent') and not m.marks
h.pv.undo()
assert before==snap() and set(m.marks)=={5}
print('PASS  Undo restores the collapsed destination after indent')
h.win.close()
pump()
