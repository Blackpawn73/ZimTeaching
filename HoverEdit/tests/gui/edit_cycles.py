"""Profile repeated draft use on an isolated Linux display."""
import gc,os,shutil,weakref,time,statistics
from pathlib import Path
os.environ['HOVEREDIT_BENCH_ROOT']=str(Path(__file__).resolve().parents[2])
from benchmark_inline import g, settle, rss
from zim.notebook import Path as ZPath

def run():
    demo=Path(__file__).resolve().parents[2]/'HeadingDemo'
    shutil.copytree(demo,g.NB_DIR,dirs_exist_ok=True)
    ctx=g.Context()
    v=ctx.session.inline
    ctx.window.open_page(ZPath('Stable blocks'))
    settle(v)
    orig=g.read('Lab record')
    refs=[]
    opens=[]
    saves=[]
    for i in range(32):
        c=list(v.cards.values())[i%3]
        t=time.perf_counter()
        c.begin_edit()
        opens.append((time.perf_counter()-t)*1000)
        d=c.draft
        assert d and not d.raw
        refs.append((weakref.ref(d),weakref.ref(d.buf),weakref.ref(d.tv)))
        if i%4==0:
            with d.buf.user_action:
                d.buf.place_cursor(d.buf.get_end_iter())
                d.buf.insert_at_cursor(' Check.')
            t=time.perf_counter()
            d.save()
            saves.append((time.perf_counter()-t)*1000)
            settle(v)
            assert c.draft is None and ' Check.' in g.read('Lab record')
            c.undo_save()
            assert orig==g.read('Lab record')
        else:
            d.cancel()
        del d
        settle(v)
        if i in (0,7,15,31):
            gc.collect()
            live=[sum(r() is not None for r in group) for group in zip(*refs)]
            print('Cycles',i+1,'live drafts, buffers, views',live,'RSS MiB',round(rss(),1))
    print('Median synchronous Edit and Save calls in ms, excluding layout and refresh',
          round(statistics.median(opens),1),round(statistics.median(saves),1))
    assert live==[0,0,0]
    print('PASS  No retained draft wrappers or buffers after 32 cycles.')
    ctx.window.close()
    g.process(160)
try:run()
finally:shutil.rmtree(g.TMP,ignore_errors=True)
