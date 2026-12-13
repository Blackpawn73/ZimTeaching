"""Zoom regressions in native Zim views, on a fresh notebook."""
import harness as h
from harness import pump,visible,PagePath,folder,Gtk
from zim.gui.pageview.find import FindQuery
from zim.gui.mainwindow import PageWindow
from stress import hit

def goto(name):
    h.win.open_page(PagePath(name))
    pump(320)
    return h.ext.model

def run():
    (folder/'Long.txt').write_text('Content-Type: text/x-zim-wiki\nWiki-Format: zim 0.6\n\n====== Title ======\n'+''.join('===== Heading %d =====\nSome test text λ\nMore text\n' % i for i in range(240)),encoding='utf-8')
    h.launch()
    m=h.ext.model
    b=m.buf
    home=folder/'Home.txt'
    orig=home.read_bytes()
    m.toggle(3)
    m.toggle(14)
    m.toggle(26)
    pump(670)
    saved=m.path.read_bytes()
    m.zoom.focus(14)
    pump(560)
    assert 'Shot noise' in visible() and '10,000 electrons' in visible() and 'Read noise' not in visible()
    assert m.hidden and all(not w.get_mapped() for w in m.hidden)
    m.zoom.up()
    assert 'Read noise' in visible() and '10,000 electrons' not in visible()
    m.collapse_all()
    assert set(m.marks)=={3,14,17,22,26}
    m.expand_all()
    assert set(m.marks)=={3,26}
    m.toggle(14)
    m.zoom.exit()
    pump(600)
    assert m.path.read_bytes()==saved and home.read_bytes()==orig
    print('PASS  Zoom preserves the fold cache and limits collapse and expand to descendants')
    m.expand_all()
    m.zoom.focus(11)
    pump()
    assert m.hidden and all(not w.get_mapped() for w in m.hidden)
    assert b.find_next(FindQuery('saturation signal'))
    pump()
    assert not m.zoom.root and 'Compare the saturation' in visible() and not m.hidden
    assert not h.ext.crumbs.bar.get_visible()
    print('PASS  Search outside the branch returns to the full page and restores embedded widgets')
    m.zoom.focus(14)
    pump()
    orig_tree=b.get_parsetree().tostring()
    with b.user_action:
        it=b.get_iter_at_line(15)
        it.forward_to_line_end()
        b.place_cursor(it)
        b.insert_at_cursor(' A test sentence.')
    pump()
    assert m.zoom.root and 'A test sentence' in visible()
    h.pv.undo()
    pump()
    assert m.zoom.root and orig_tree==b.get_parsetree().tostring()
    h.pv.redo()
    pump()
    assert m.zoom.root and 'A test sentence' in visible()
    h.pv.save_changes()
    assert 'A test sentence' in home.read_text() and 'saturation signal' in home.read_text()
    assert 'Pinned photodiode' in home.read_text() and '10000' in home.read_text()
    print('PASS  Edits, undo, redo and saving preserve text and tables outside the zoomed section')
    with b.user_action:
        it=b.get_iter_at_line(14)
        it.forward_to_line_end()
        b.insert(it,' notes')
    pump(320)
    assert h.ext.crumbs.current.get_text()=='Shot noise notes',h.ext.crumbs.current.get_text()
    assert m.zoom.root.line==14
    print('PASS  Editing the heading updates the active breadcrumb')
    with b.user_action:
        it=b.get_iter_at_line(16)
        b.insert(it,'Another line.\n')
    pump(300)
    h.ext.crumbs.links[11].clicked()
    pump()
    assert m.zoom.root.line==11
    h.pv.undo()
    pump()
    print('PASS  An ancestor stays clickable after the section length changes')
    m.zoom.focus(17)
    m.zoom.up()
    m.zoom.move(-1)
    assert m.zoom.root.line==17
    m.zoom.focus(11)
    assert m.zoom.index==len(m.zoom.history)-1
    m.zoom.exit()
    assert not m.zoom.history
    print('PASS  A new branch replaces forward history and returning to the page clears it')
    m.zoom.focus(11)
    h.pv.save_changes()
    goto('Lists')
    m=goto('Home')
    assert not m.zoom.root and 'Pinned photodiode' in visible()
    print('PASS  Page changes end zoom without persisting it in the notebook')
    m=goto('Lists')
    b=m.buf
    m.zoom.focus(4)
    pump()
    with b.user_action:
        b.delete(b.get_iter_at_line(4),b.get_iter_at_line(5))
    pump()
    assert not m.zoom.root and 'Lab checklist' in visible() and 'Acquisition' in visible()
    print('PASS  Deleting the focused parent exits zoom instead of focusing its successor')
    m=goto('Long')
    tree=m.buf.get_parsetree().tostring()
    for i in range(40):
        line=1+3*((i*59)%240)
        m.zoom.focus(line)
        hit(h.tv)
        pump(32)
        assert m.zoom.root.line==line and visible().count('Heading ')==1
        m.zoom.exit()
        hit(h.tv)
        pump(32)
    assert m.buf.get_parsetree().tostring()==tree and not h.pv.page.modified
    print('PASS  Forty deep jumps with pointer queries on a 240-section page preserve the parse tree')
    m.zoom.focus(31)
    pump()
    h.pm.remove_plugin('zimfold')
    pump()
    assert visible().count('Heading ')==240 and not m.zoom.root
    print('PASS  Disabling the plugin restores the full document and removes the controls')
    h.win.close()
    pump()
    assert not h.dialogs
if __name__=='__main__':run()
