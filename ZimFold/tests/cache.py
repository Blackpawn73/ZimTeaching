"""Checks of local cache lifetime, reloading and failure isolation."""
import harness as h
from harness import pump, PagePath

h.launch()
m=h.ext.model
page=h.folder/'Home.txt'
orig=page.read_bytes()
m.toggle(14)
m.toggle(26)
pump(610)
assert m.path.exists()
first=m.path.read_bytes()
assert not h.pv.page.modified
print('PASS  Autosave updates local fold state while the view stays open')
h.pv.page.reload_textbuffer()
pump(700)
assert set(m.marks)=={14,26} and m.hidden
assert m.path.read_bytes()==first and page.read_bytes()==orig
print('PASS  Native full-page reload preserves folds, the hidden table and source data')

# A blocked replace must leave the previous complete file intact.
from zim.plugins.zimfold import state
from unittest.mock import patch
with patch.object(state.os,'replace',side_effect=PermissionError('test')):
    m.toggle(11)
    pump(550)
assert 11 in m.marks and m.path.read_bytes()==first
assert not list(m.path.parent.glob('.fold-*'))
print('PASS  Simulated cache write failure preserves the previous record and active folds')
m.toggle(11)
m.toggle(3)
pump(580)
assert m.path.read_bytes()!=first
assert page.read_bytes()==orig
print('PASS  The next fold succeeds after a transient write failure')

# Check the close path before a pending scan of the revised outline has run.
b=m.buf
with b.user_action:
    b.insert(b.get_iter_at_line(2),'An inserted line\n')
h.win.open_page(PagePath('Lists'))
pump(300)
h.win.open_page(PagePath('Home'))
pump(350)
m=h.ext.model
assert set(m.marks)=={4,15,27},m.marks
assert 'An inserted line' in page.read_text()
print('PASS  Rapid page switching after an insertion flushes the latest positions')
h.win.close()
pump()
assert not h.dialogs
