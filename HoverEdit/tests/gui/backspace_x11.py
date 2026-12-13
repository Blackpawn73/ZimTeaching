"""Regression for a scrolled TEXT child jumping above its link on Backspace."""
import os, sys
if os.getenv('HOVEREDIT_BENCH_ROOT'):
    sys.path.insert(0, os.path.join(os.environ['HOVEREDIT_BENCH_ROOT'], 'tests', 'gui'))
from edit_x11 import *
from x11_smoke import xt, flush

put('Physics','====== Physics ======\n===== Boson {{id: he-0123456789abcdef}} =====\n\n===== Other =====\nMore text.\n')
prefix = '====== Position ======\n' + 'Prior line\n'*30
put('Position',prefix + '''The RMS shot noise is 10 electrons.
1. rr
	a. pp
	b. kk

See [[Physics|shot noise]]

END SLIDE


BEGIN SLIDE: Quantum mech

A pixel collects 100 electrons on average.

What is the expected noise?


↳ [[Physics#he-0123456789abcdef|Boson]]



See [[Physics|shot noise]]

END SLIDE
''' + 'Later line\n'*30)
put('Figures', prefix + '↳ [[Noise Physics#shot-noise|Equation]]\n\n\nAfter.\n' + 'Notes\n'*26)
T = Gtk.TextWindowType.TEXT


def run():
    if '--standalone' not in sys.argv:
        shutil.copytree(os.environ['ZIMFOLD_SOURCE'], Path(g.PLUGIN_DST).parent/'zimfold')
        g.PluginManager.load_plugin('zimfold')
    ctx = g.Context()
    v = ctx.session.inline
    ctx.window.resize(1000,630)
    move(1500,930)
    print('HoverEdit',ctx.mod.__version__,'Zim',g.zim.__version__)
    def go(name):
        ctx.window.open_page(ZPath(name))
        process(580)
        v.tv.grab_focus()
        return next(iter(v.cards.items()))
    def check(note, n, card):
        tv, b = v.tv, v.buf
        assert card.get_mapped() and card.line()==n
        top,h = tv.get_line_yrange(b.get_iter_at_line(n))
        expected = tv.buffer_to_window_coords(T, 0, top+h-card.gap+5)[1]
        rect = card.get_allocation()
        actual = card.get_window().get_origin()[-1] - tv.get_window(T).get_origin()[-1]
        print(note,'scroll',tv.get_visible_rect().y,'expected',expected,'allocation',rect.y,'window',actual)
        assert abs(actual-expected)<=2 and abs(rect.y-expected)<=2
        assert actual+rect.height <= tv.buffer_to_window_coords(T,0,top+h)[1]+1
    def aim(n, offset):
        v.buf.place_cursor(v.buf.get_iter_at_line(n+1))
        process(340)
        y = v.tv.get_line_yrange(v.buf.get_iter_at_line(n))[0]
        v.tv.get_vadjustment().set_value(y-offset)
        process(350)
        assert v.tv.get_visible_rect().y > 100
    def send(k):
        for down in (1,0):
            xt.XTestFakeKeyEvent(display,lib.XKeysymToKeycode(display,k),down,0)
        flush(70)
    source = g.read('Physics')
    n,c = go('Position')
    b = v.buf
    initial = text(b)
    aim(n,195)
    check('before',n,c)
    send(Gdk.KEY_BackSpace)
    check('after Backspace',n,c)
    process(350)
    check('settled',n,c)
    assert b.get_insert_iter().get_line()==n and b.get_insert_iter().ends_line()
    assert text(b)==initial.replace('↳ Boson\n\n','↳ Boson\n',1)
    assert g.read('Physics')==source
    print('PASS  Backspace below the stable reference deletes just the blank line.')
    ctx.host.undo()
    process(310)
    assert text(b)==initial
    check('undo',n,c)
    ctx.host.redo()
    process(320)
    check('redo',n,c)
    send(Gdk.KEY_Return)
    process(280)
    assert text(b)==initial
    check('Enter',n,c)
    print('PASS  Undo, redo and Enter keep the same reference and restore the host text.')
    for offset in (35,145,250):
        aim(n,offset)
        send(Gdk.KEY_BackSpace)
        process(260)
        check('repeat',n,c)
        send(Gdk.KEY_Return)
        process(240)
        check('restore',n,c)
    ctx.window.resize(790,600)
    process(460)
    check('resize',n,c)
    assert text(b)==initial
    print('PASS  Repeated scroll and resize keep the native card window inside the gap.')
    n,c = go('Figures')
    aim(n,132)
    check('equation',n,c)
    send(Gdk.KEY_BackSpace)
    process(330)
    check('equation backspace',n,c)
    assert c.images and c.images[0]
    c.begin_edit()
    process(280)
    check('draft',n,c)
    cancel(c)
    check('cancel',n,c)
    print('PASS  An illustrated excerpt, its editor and the restored preview stay aligned.')
    ctx.window.close()
    process(180)

if __name__ == '__main__':
    try: run()
    finally:
        lib.XCloseDisplay(display)
        shutil.rmtree(g.TMP,ignore_errors=True)
