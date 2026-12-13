"""Additional integration cases for interrupted inline work and ownership."""
from edit_x11 import *
from zim.notebook import Path as ZPath
from pathlib import Path


def run_cases():
    put('Unsafe', '''====== Unsafe ======
===== Result =====
{{id: previous}}
A value.
===== Repeat =====
First.
===== Repeat =====
Second.
''')
    put('View', '''====== View ======
↳ [[Unsafe#previous|Result]]
↳ [[Unsafe#repeat|Duplicate]]
''')
    ctx=g.Context()
    v=ctx.session.inline
    def go(name):
        ctx.window.open_page(ZPath(name))
        process(450)
        return list(v.cards.values())
    first,dup=go('View')
    dup.begin_edit()
    assert not dup.draft and 'Repeated' in dup.title.get_text()
    first.begin_edit()
    assert first.draft and first.draft.value()=='A value.'
    append(first.draft,' New.')
    first.draft.save()
    process(360)
    assert '{{id: previous}}\nA value. New.' in g.read('Unsafe')
    print('PASS  Legacy ID under heading remains untouched. Ambiguous implicit headings refuse Edit.')
    node = g.nested(ctx,'Unsafe#previous')
    first.begin_edit()
    assert not first.draft and 'preview' in first.title.get_text(), first.title.get_text()
    assert node.controller.request_close()
    process(220)
    first.begin_edit()
    assert first.draft
    d=first.draft
    append(d,' Kept.')
    original=g.read('Unsafe')
    buf=first.target.page.get_textbuffer()
    assert buf is not None
    with buf.user_action:
        buf.insert(buf.get_end_iter(),'Live draft.')
    d.save()
    assert first.draft and buf.get_modified() and 'unsaved changes' in d.status.get_text()
    assert g.read('Unsafe')==original
    buf.undostack.undo()
    ctx.nb.store_page(first.target.page)
    process(280)
    cancel(first)
    print('PASS  Existing popup and unsaved live buffer both block competing edits.')
    first.begin_edit()
    assert first.draft
    d=first.draft
    append(d,' Kept after conflict.')
    go('Materials')
    put('Unsafe',g.read('Unsafe')[len(header):].replace('A value.', 'A newer value.'))
    first=go('View')[0]
    first.begin_edit()
    d=first.draft
    assert d and d.conflict and not d.save_button.get_sensitive()
    d.save()
    assert 'Kept after conflict.' not in g.read('Unsafe') and 'Kept after conflict.' in d.value()
    d.copy()
    assert 'Kept after conflict.' in Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD).wait_for_text()
    cancel(first)
    print('PASS  A recovered stale draft is copyable and cannot overwrite a newer source.')
    c=go('Home')[0]
    c.begin_edit()
    d=c.draft
    a=d.buf.get_start_iter()
    while not a.is_end() and not a.get_pixbuf():
        a.forward_char()
    assert a.get_pixbuf()
    z=a.copy()
    z.forward_char()
    with d.buf.user_action:
        d.buf.delete(a,z)
    before=g.read('Noise Physics')
    d.save()
    assert c.draft and g.read('Noise Physics')==before
    d.buf.undostack.undo()
    assert d.value()==d.initial
    d.cancel()
    print('PASS  Deleting a rendered equation cannot remove the source object. Local undo restores it.')
    go('Stable blocks')
    c=list(v.cards.values())[1]
    c.begin_edit()
    process(150)
    key(Gdk.KEY_End,ctrl)
    Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD).set_text(' Pasted text.',-1)
    key(Gdk.KEY_v,ctrl)
    process(210)
    assert c.draft.value().endswith(' Pasted text.'), c.draft.value()
    cancel(c)
    print('PASS  Pasting plain text changes only the draft.')
    ctx.window.close()
    process(160)

if __name__=='__main__':
    try: run_cases()
    finally:
        lib.XCloseDisplay(display)
        shutil.rmtree(g.TMP,ignore_errors=True)
