"""Real native editor checks on fresh copies of the demo."""
import harness as h
from harness import pump
from zim.gui.pageview.serialize import textbuffer_internal_serialize_range as serialize


def goto(page):
    h.win.open_page(h.PagePath(page))
    pump(160)
    global m,b
    m = h.ext.model
    b = m.buf


def text(line):
    return b.get_text(*b.get_line_bounds(line), True).rstrip('\n')


def data():
    return serialize(b,*b.get_bounds())


def apply(line, op, col=3):
    b.place_cursor(b.get_iter_at_line_offset(line,col))
    return m.editor.apply(h.ext,op)


def check(line,op,verify,col=3):
    orig = data()
    assert apply(line,op,col), (line,op)
    after = data()
    assert verify(), (line,op)
    h.pv.undo()
    assert data() == orig and not m.busy, (line,op,'undo')
    h.pv.redo()
    assert data() == after and verify() and not m.busy, (line,op,'redo')
    h.pv.undo()
    assert data() == orig


def run():
    hdr = 'Content-Type: text/x-zim-wiki\nWiki-Format: zim 0.6\n\n'
    (h.folder/'Offset.txt').write_text(hdr+'====== Offset ======\n9. Nine\n10. Ten\n11. Eleven\n\nd. Delta\ne. Echo\nf. Foxtrot\n')
    h.launch()
    goto('Branches')
    m.toggle(5)
    check(5,'up',lambda: text(4)=='A. Mathematics' and text(5)=='1. Algebra' and
          text(7)=='B. General Notes' and text(8)=='C. Physics' and set(m.marks)=={4} and
          'Algebra' not in h.visible() and 'General Notes' in h.visible())
    assert set(m.marks)=={5}
    print('PASS  A/B/C links and a folded numbered subtree move together and undo in one step')
    m.expand_all()
    check(4,'down',lambda: text(4)=='A. Mathematics' and text(7)=='B. General Notes')
    check(6,'down',lambda: text(6)=='1. Calculus' and text(7)=='2. Algebra' and text(9)=='1. Particle physics')
    print('PASS  Down on both parent and leaf preserves independent counters')
    check(17,'down',lambda: text(17)=='a. Acquire flat fields' and text(18)=='b. Acquire dark frames'
          and b.get_link_data(b.get_iter_at_line_offset(17,12))['href']=='Lists')
    print('PASS  Lowercase labels follow position and rich links follow the text')
    check(16,'indent',lambda: text(16)=='c. Measure' and b.get_indent(17)==2 and text(19)=='2. Analyse')
    check(14,'outdent',lambda: text(14)=='a. Fix exposure' and text(15)=='2. Stabilize temperature'
          and text(16)=='3. Measure' and text(19)=='4. Analyse' and b.get_indent(14)==1)
    print('PASS  Indent and outdent close gaps and leave later children with their original parent')
    check(5,'indent',lambda: text(5)=='1. Mathematics' and b.get_indent(6)==2 and text(8)=='B. Physics')
    check(6,'outdent',lambda: text(6)=='1. Calculus' and text(7)=='C. Algebra' and text(8)=='D. Physics')
    print('PASS  New and existing levels adopt the destination numbering style')
    check(22,'down',lambda: b.get_bullet(24)=='checked-box' and 'Review' in text(23) and 'Archive' in text(22))
    print('PASS  Checkbox state travels with the branch through move, undo and redo')
    check(12,'up',lambda: text(3)=='Workflow' and text(12)=='Topics' and text(4)=='1. Prepare')
    check(12,'indent',lambda: next(x.level for x in m.items if x.line==12)==3 and b.get_indent(14)==1)
    print('PASS  Heading moves and depth changes retain body text, nested levels and list syntax')
    m.zoom.focus(12)
    check(16,'up',lambda: m.zoom.root and m.zoom.root.line==12 and text(13)=='1. Measure')
    assert m.zoom.root and not apply(12,'down') and not apply(13,'up')
    m.zoom.exit()
    print('PASS  Editing children within zoom preserves the path and cannot cross its boundary')
    before=data()
    for n,op in [(4,'up'),(4,'indent'),(8,'down'),(4,'outdent'),(1,'down'),(3,'outdent')]:
        assert not apply(n,op), (n,op)
    b.select_range(b.get_iter_at_line(5),b.get_iter_at_line(7))
    assert not m.editor.apply(h.ext,'up')
    h.tv.set_editable(False)
    assert not apply(5,'up') and data()==before
    h.tv.set_editable(True)
    print('PASS  Selection, read-only, plain body, first/last sibling and root guards')
    goto('Offset')
    check(2,'up',lambda: text(1)=='9. Ten' and text(2)=='10. Nine' and text(3)=='11. Eleven'
          and b.get_insert_iter().get_line_offset()==4,5)
    check(6,'up',lambda: text(5)=='d. Echo' and text(6)=='e. Delta')
    print('PASS  Custom starts and the cursor survive a change between 9 and 10')
    with b.user_action:
        b._replace_bullet(2,'13.')
    m.sync()
    check(1,'renumber',lambda: text(2)=='10. Ten' and text(3)=='11. Eleven')
    print('PASS  Renumber Current List repairs a broken sequence and is independently undoable')
    end = b.get_end_iter()
    if end.starts_line():
        a=end.copy()
        a.backward_char()
        with b.user_action: b.delete(a,end)
        m.sync()
    check(7,'up',lambda: text(6)=='e. Foxtrot' and text(7)=='f. Echo' and not b.get_end_iter().starts_line())
    print('PASS  Moving a final item with no trailing newline keeps the last line intact')
    goto('Home')
    check(26,'up',lambda: text(11)=='Dynamic range' and len(list(b.list_objectanchors()))==1)
    print('PASS  A complete section containing a live table moves, undoes and redoes')
    goto('Branches')
    assert apply(5,'up')
    h.pv.save_changes()
    src = (h.folder/'Branches.txt').read_text()
    assert 'A. [[Mathematics]]\n\t1. Algebra\n\t2. Calculus\nB. [[General Notes]]\nC. [[Physics]]' in src,src
    print('PASS  Saved wiki has the new order with original links and child numbering')
    h.win.close()
    pump()
    assert not h.dialogs

if __name__=='__main__':run()
