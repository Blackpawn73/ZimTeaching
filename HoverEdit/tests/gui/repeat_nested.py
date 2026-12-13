"""Reuse four actual editors for 50 passes under GTK."""
from gui_integration import Context, process, snapshot, NB_DIR, TMP, shutil, gc, rss_kb
from zim.gui.pageview import PageView, TextBuffer
def stats():
    gc.collect()
    return tuple(sum(isinstance(o, k) for o in gc.get_objects()) for k in (PageView,TextBuffer))+(rss_kb(),)
def run():
    ctx=Context()
    ctx.prefs['hover_delay_ms']=50
    ctx.prefs['dismiss_delay_ms']=10000
    before=snapshot(NB_DIR)
    for i in range(55):
        node=ctx.session
        for href in ('Research','+Image Sensors','Fano Noise','Photon Detection'):
            node.host.textview.emit('link-enter',{'href':href})
            process(85)
            assert node.is_visible() and node.editor.page
            node=node.child
        assert ctx.session.controller.request_close()
        process(40)
        if i==4:
            initial=stats()
            print('After 5 warmup cycles (PageViews, TextBuffers, RSS KiB)',initial)
    final=stats()
    print('After 50 additional cycles',final)
    assert final[0]==initial[0] and final[1]<=initial[1]+2
    assert before==snapshot(NB_DIR)
    ctx.window.close()
    process(200)
    print('PASS  Reuse and no notebook writes during preview-only cycles')
if __name__=='__main__':
    try:
        run()
    finally:
        shutil.rmtree(TMP,ignore_errors=True)
