"""Disposable notebook, revision tracking and immediate dialog cancellation."""
import os,time,shutil
from pathlib import Path
import gui_integration as g

header='Content-Type: text/x-zim-wiki\nWiki-Format: zim 0.6\n\n'
def add(i, heading):
    page = Path(g.NB_DIR)/('Topic_%04d.txt' % i)
    page.write_text(header+'====== Topic %04d ======\n===== %s =====\nText.\n' % (i,heading), encoding='utf-8')
    return page

for i in range(305):
    add(i,'Exposure series %04d' % i)


def run():
    c=g.Context()
    g.process(300)
    from zim.plugins.hoveredit.picker import LinkPicker
    from zim.plugins.hoveredit import catalog
    raw_read = catalog._read
    counts = []
    def counted(layout, pending, out, stop):
        counts.append(len(pending))
        return raw_read(layout,pending,out,stop)
    catalog._read=counted
    def perform(text):
        d=LinkPicker(c.host)
        d.show_all()
        d.query.set_text(text)
        limit=time.monotonic()+20
        while not d.catalog.done and time.monotonic()<limit:g.process(50)
        assert d.catalog.done and not d.catalog.failed
        return d
    before=g.snapshot(g.NB_DIR)
    d=perform('exposure series 0256')
    assert d.selected()[3]=='Exposure series 0256'
    print('PASS  Direct match with',d.catalog.total,'indexed pages')
    d.destroy()
    cold=sum(counts)
    d=perform('series 0009')
    assert sum(counts)==cold and cold>=305
    assert d.selected()[3]=='Exposure series 0009'
    d.destroy()
    assert g.snapshot(g.NB_DIR)==before
    print('PASS  Unchanged files use the memory cache on reopening with no notebook writes')
    updated=add(256,'A revised heading')
    now=time.time()+3
    os.utime(updated,(now,now))
    c.nb.index.check_and_update()
    d=perform('revised heading')
    assert d.selected()[4]=='Topic 0256'
    d.query.set_text('exposure series 0256')
    assert not len(d.store)
    assert sum(counts)==cold+1,counts
    d.destroy()
    print('PASS  Only the changed file is reparsed and the old title disappears')
    catalog._cache.clear()
    d=LinkPicker(c.host)
    d.show_all()
    d.query.set_text('series')
    idx=d.catalog
    d.destroy()
    g.process(240)
    assert idx._stop.is_set() and not idx._timer and idx._updated is None
    print('PASS  Closing the picker stops its reader and removes its GTK timer')
    c.window.close()
    g.process(150)

if __name__=='__main__':
    try:run()
    finally:shutil.rmtree(g.TMP,ignore_errors=True)
