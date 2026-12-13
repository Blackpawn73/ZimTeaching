"""Measure the same workload in two source checkouts on an isolated GTK display.
Set HOVEREDIT_BENCH_ROOT to the source root under test. Run in separate processes.
"""
import os,sys,time,json,gc,statistics,shutil
from pathlib import Path
sys.path.insert(0,str(Path(os.environ['HOVEREDIT_BENCH_ROOT'])/'tests'/'gui'))
import gui_integration as g
from gi.repository import Gtk
from zim.notebook import Path as ZPath

def write(name,content):
    Path(g.page_file(name)).write_text('Content-Type: text/x-zim-wiki\nWiki-Format: zim 0.6\n\n'+content,encoding='utf-8')

def rss():
    return int(Path('/proc/self/status').read_text().split('VmRSS:')[1].split()[0])/1024

def settle(v):
    start=time.monotonic()
    quiet=None
    while time.monotonic()-start < 12:
        for i in range(60):
            if not Gtk.events_pending():
                break
            Gtk.main_iteration_do(False)
        if not (v.timer or v.reader or v.layout_id or any(getattr(c,'busy',False) for c in v.cards.values())):
            quiet=quiet or time.monotonic()
            if time.monotonic()-quiet > .035:
                return
        else:
            quiet=None
        time.sleep(.002)
    raise RuntimeError('preview did not settle')

def measure():
    demo=Path(__file__).resolve().parents[2]/'HeadingDemo'
    for name in ('Noise_Physics.txt','Noise_Physics'):
        f=demo/name
        (shutil.copytree if f.is_dir() else shutil.copy2)(f,Path(g.NB_DIR)/name)
    write('Home','====== Home ======\nPlain text.\n')
    write('Notes','====== Notes ======\n'+''.join('===== Topic %d =====\n'%i+'**Measurement** and //analysis//. Signal and noise.\n'*18 for i in range(12)))
    write('Study','====== Study ======\nA paragraph.\n'+''.join('↳ [[Notes#topic-%d|Topic %d]]\n'%(i,i) for i in range(12)))
    write('Figures','====== Figures ======\nA paragraph.\n'+('↳ [[Noise Physics#shot-noise|Equation]]\n↳ [[Noise Physics#noise-floor|Graph]]\n'*6))
    c=g.Context()
    v=c.session.inline
    g.process(350)
    out={'version':c.mod.__version__}
    for page in ('Study','Figures'):
        cpu=[]; times=[]; edits=[]; creates=[]
        from zim.plugins.hoveredit.inline import Card
        old=Card.__init__
        def count(self,*a):
            creates.append(1)
            old(self,*a)
        Card.__init__=count
        for trial in range(4):
            c.window.open_page(ZPath('Home'));settle(v)
            gc.collect()
            mem=rss()
            a=time.perf_counter();u=time.process_time()
            c.window.open_page(ZPath(page));settle(v)
            assert len(v.cards)==12
            times.append((time.perf_counter()-a)*1000)
            cpu.append((time.process_time()-u)*1000)
            if trial==0:
                growth=rss()-mem
                b=c.host.textview.get_buffer()
                creates.clear()
                for j in range(5):
                    u=time.process_time()
                    b.insert(b.get_iter_at_line(1),'Extra line\n')
                    settle(v)
                    c.host.undo()
                    settle(v)
                    edits.append((time.process_time()-u)*1000)
                churn=len(creates)
        Card.__init__=old
        out[page]=dict(open_ms=round(statistics.median(times),1),open_cpu_ms=round(statistics.median(cpu),1),edit_pair_cpu_ms=round(statistics.median(edits),1),widgets_recreated=churn,first_rss_delta_mib=round(growth,1))
    c.window.close()
    print(json.dumps(out))
if __name__=='__main__':
    try: measure()
    finally: shutil.rmtree(g.TMP,ignore_errors=True)
