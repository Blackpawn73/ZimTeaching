"""Look for retained excerpt widgets after opening and closing illustrated notes."""
from pathlib import Path
import gc, shutil, weakref, os
os.environ['HOVEREDIT_BENCH_ROOT']=str(Path(__file__).resolve().parents[2])
from benchmark_inline import g, settle, rss, ZPath
def run():
    demo=Path(__file__).resolve().parents[2]/'HeadingDemo'
    shutil.copytree(demo,g.NB_DIR,dirs_exist_ok=True)
    ctx=g.Context()
    v=ctx.session.inline
    settle(v)
    refs=[]
    for i in range(16):
        if i:
            ctx.window.open_page(ZPath('Home'))
            settle(v)
        assert len(v.cards)==2 and all(c.images and c.images[0] for c in v.cards.values())
        refs.extend(weakref.ref(c) for c in v.cards.values())
        ctx.window.open_page(ZPath('Materials'))
        settle(v)
        assert not v.cards
        if i in (0,3,7,15):
            gc.collect()
            live=sum(r() is not None for r in refs)
            print('Cycles',i+1,'live cards',live,'cache bytes',v.cache.size,'RSS MiB',round(rss(),1))
    assert live==0
    assert len(v.cache.items)==2
    print('PASS  No retained cards in the sample and two cached thumbnails')
    ctx.window.close()
    g.process(160)
if __name__=='__main__':
    try: run()
    finally: shutil.rmtree(g.TMP,ignore_errors=True)
