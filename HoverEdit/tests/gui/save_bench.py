"""Measure from inline Save to a draw with the new contents using a real Zim window.
Set HOVEREDIT_BENCH_ROOT to the release to test. No input injection or user data.
"""
import os,sys,time,json,gc,statistics,shutil
from pathlib import Path
sys.path.insert(0,str(Path(os.environ['HOVEREDIT_BENCH_ROOT'])/'tests'/'gui'))
from benchmark_inline import g, write, settle, Gtk, ZPath
from gi.repository import GLib


def run():
    demo = Path(__file__).resolve().parents[2]/'HeadingDemo'
    shutil.copytree(demo,g.NB_DIR,dirs_exist_ok=True)
    for name in ('Small','Medium','Large'):
        extra={'Small':4,'Medium':190,'Large':1500}[name]
        write(name,'====== %s ======\n===== Trial =====\nSignal **100** electrons.\n===== Notes =====\n'%name+
              'The **calibration** uses //independent// samples for each detector.\n'*extra)
    write('Single','====== Single ======\n↳ [[Small#trial|Trial]]\n')
    write('Dozen','====== Dozen ======\n↳ [[Small#trial|Trial]]\n'+
          ''.join('↳ [[Ref %s#test|Test %s]]\n'%(i,i) for i in range(11)))
    for i in range(11):
        write('Ref '+str(i),'====== Reference ======\n===== Test =====\nUnrelated.\n')
    for name in ('Medium','Large'):
        write('Show '+name,'====== View ======\n↳ [[%s#trial|Trial]]\n'%name)
    ctx=g.Context()
    v=ctx.session.inline
    from zim.plugins.hoveredit.inline import Card
    update=Card.update
    touched=set()
    def observe(card,*a,**kw):
        touched.add(card.href)
        return update(card,*a,**kw)
    Card.update=observe
    output={'version':ctx.mod.__version__,'pages':{}}
    def pump(until):
        deadline=time.monotonic()+12
        while not until():
            if time.monotonic()>deadline: raise RuntimeError('No fresh draw')
            if Gtk.events_pending():
                Gtk.main_iteration_do(False)
            else:
                time.sleep(.001)
    for page in ('Single','Dozen','Home','Show Medium','Show Large'):
        ctx.window.open_page(ZPath(page))
        settle(v)
        c=next(iter(v.cards.values()))
        assert c.get_mapped()
        f=Path(g.page_file(c.target.page.name))
        samples=[]
        trials=3 if page=='Show Large' else 5
        for i in range(trials):
            c.begin_edit()
            settle(v)
            d=c.draft
            assert d and not d.raw
            marker=' Change %d.' % (i+1)
            with d.buf.user_action:
                d.buf.place_cursor(d.buf.get_end_iter())
                d.buf.insert_at_cursor(marker)
            g.process(70)
            seen=[]
            def drew(card, cr):
                if not seen and not card.draft and not card.busy and marker in card.body.get_text():
                    seen.append(time.perf_counter())
                return False
            sid=c.connect_after('draw',drew)
            touched.clear()
            start=time.perf_counter()
            d.save()
            sync=time.perf_counter()
            assert not c.draft, d.status.get_text()
            pump(lambda: bool(seen))
            settle(v)
            c.disconnect(sid)
            assert marker in f.read_text()
            samples.append([round(1000*(sync-start),1),round(1000*(seen[0]-start),1),len(touched)])
        result=dict(source_bytes=f.stat().st_size,trials=samples,
                    median_sync_ms=statistics.median(s[0] for s in samples),
                    median_draw_ms=statistics.median(s[1] for s in samples),
                    updated_cards=max(s[2] for s in samples))
        output['pages'][page]=result
        print(page,result,file=sys.stderr,flush=True)
    ctx.window.close()
    g.process(150)
    print(json.dumps(output,indent=2))
if __name__=='__main__':
    try: run()
    finally: shutil.rmtree(g.TMP,ignore_errors=True)
