"""Regression cases for verified inline refresh on a private Zim notebook."""
from edit_x11 import g, put, append, cancel, process, lib, display, Path, shutil, ZPath
from unittest.mock import patch


def run():
    put('Shared', '====== Shared ======\n===== First =====\nInitial μ.\n===== Last =====\nSecond.\n')
    path = Path(g.page_file('Shared'))
    path.write_bytes(path.read_bytes().replace(b'\n', b'\r\n'))
    put('Cards', '====== Cards ======\n↳ [[Shared#first|A]]\n↳ [[Shared#first|B]]\n'
                 '↳ [[Shared|Full page]]\n↳ [[Shared#last|Other section]]\n↳ [[Items#signal|Unrelated]]\n')
    ctx = g.Context()
    v = ctx.session.inline
    ctx.window.open_page(ZPath('Cards'))
    process(600)
    a, b, full, other, unrelated = v.cards.values()
    from zim.plugins.hoveredit.inline import Card
    update = Card.update
    touched = []
    def observe(card, *args, **kwargs):
        touched.append(card)
        return update(card, *args, **kwargs)
    with patch.object(Card, 'update', observe):
        a.begin_edit()
        d = a.draft
        assert d and 'μ' in d.value()
        append(d, ' New λ.')
        d.save()
        assert not a.draft and all('New λ.' in c.body.get_text() for c in (a, b, full))
        process(400)
        assert touched == [a, b, full], [c.href for c in touched]
        assert 'Second.' in other.body.get_text() and 'Initial body.' in unrelated.body.get_text()
        touched.clear()
        a.undo_save()
        assert all('New λ.' not in c.body.get_text() for c in (a, b, full))
        process(400)
        assert touched == [a, b, full] and 'Initial μ.' in g.read('Shared')
    print('PASS  CRLF input, Unicode, duplicate and whole-page cards refresh on save and undo. Other cards stay untouched.')
    a.begin_edit()
    d = a.draft
    assert not d.raw
    append(d, ' [[Items#signal|Related signal]]')
    d.save()
    assert not a.draft and '[[Items#signal|Related signal]]' in g.read('Shared')
    assert all('Related signal' in c.body.get_text() and '[[' not in c.body.get_text()
               for c in (a, b, full))
    a.undo_save()
    assert 'Related signal' not in g.read('Shared')
    process(320)
    print('PASS  A typed Zim link saves, renders its label and can be undone.')
    before = path.read_bytes()
    a.begin_edit()
    d = a.draft
    append(d, ' {{id: injected}}')
    d.save()
    assert a.draft and path.read_bytes() == before and 'unchanged' in d.status.get_text()
    cancel(a)
    a.begin_edit()
    d = a.draft
    append(d, 'x' * 16000)
    d.save()
    assert a.draft and path.read_bytes() == before and 'Large section' in d.status.get_text()
    cancel(a)
    print('PASS  New anchors and oversized drafts are rejected before writing.')
    ctx.window.open_page(ZPath('Home'))
    process(600)
    eq, graph = v.cards.values()
    first, second = eq.images, graph.images
    assert first[0] and second[0]
    eq.begin_edit()
    append(eq.draft, ' Updated.')
    with patch.object(v.cache, 'request', wraps=v.cache.request) as load:
        eq.draft.save()
        process(350)
        assert eq.images is first and graph.images is second and 'Updated.' in eq.body.get_text()
        eq.undo_save()
        process(350)
        assert 'Updated.' not in eq.body.get_text() and load.call_count == 0
        v.refresh()
        process(500)
        assert load.call_count >= 1 and eq.images[0]
    print('PASS  Loaded equation and chart survive a text save and undo. Manual refresh rechecks media.')
    ctx.window.open_page(ZPath('Cards'))
    process(480)
    a = next(iter(v.cards.values()))
    a.begin_edit()
    d = a.draft
    append(d, ' My edit.')
    store = ctx.nb.store_page
    def race(page):
        store(page)
        path.write_bytes(path.read_bytes().replace(b'Second.', b'Newer!'))
    with patch.object(ctx.nb, 'store_page', race):
        d.save()
    assert a.draft is d and 'verification failed' in d.status.get_text()
    assert 'My edit.' in d.value() and b'Newer!' in path.read_bytes() and a.last_save is None
    d.save()
    assert 'changed' in d.status.get_text() and b'Newer!' in path.read_bytes()
    cancel(a)
    print('PASS  A disk edit immediately after store fails verification. Retrying cannot overwrite it.')
    ctx.window.close()
    process(190)


if __name__ == '__main__':
    try:
        run()
    finally:
        lib.XCloseDisplay(display)
        shutil.rmtree(g.TMP, ignore_errors=True)
