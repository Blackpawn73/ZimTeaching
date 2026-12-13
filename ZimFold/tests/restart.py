"""Fresh Zim processes sharing only a disposable notebook and XDG profile."""
import os, subprocess, sys, tempfile
from pathlib import Path


def main():
    with tempfile.TemporaryDirectory(prefix='fold-restart-') as tmp:
        def launch(step, book='notebook'):
            env=dict(os.environ, ZIMFOLD_TEST_PROFILE=tmp, ZIMFOLD_TEST_BOOK=book)
            subprocess.run([sys.executable,'-u',__file__,step],env=env,check=True)
        launch('seed')
        folder=Path(tmp)/'notebook'
        initial={p.name:(p.read_bytes(),p.stat().st_mtime_ns) for p in folder.glob('*.txt')}
        launch('reopen')
        assert initial=={p.name:(p.read_bytes(),p.stat().st_mtime_ns) for p in folder.glob('*.txt')}
        print('PASS  No page bytes or timestamps changed between Zim processes')
        launch('independent','second-book')
        launch('optout')
        page=folder/'Home.txt'
        text=page.read_text()
        text=text.replace('===== Pixel architecture =====','A line added above.\n===== Pixel architecture =====')
        text=text.replace('===== Dynamic range =====','===== Renamed range =====')
        page.write_text(text)
        dup=folder/'Duplicates.txt'
        text=dup.read_text().replace('===== Same =====\nAlpha\n===== Same =====\nBeta',
                                     '===== Same =====\nBeta\n===== Same =====\nAlpha')
        dup.write_text(text)
        launch('changed')
        launch('reset')
        launch('corrupt')
        launch('repaired')


def worker(step):
    import harness as h
    def goto(page):
        h.win.open_page(h.PagePath(page))
        h.pump(175)
        return h.ext.model
    if step=='seed':
        (h.folder/'Duplicates.txt').write_text('Content-Type: text/x-zim-wiki\nWiki-Format: zim 0.6\n\n'
            '====== Experiments ======\n===== Same =====\nAlpha\n===== Same =====\nBeta\n'
            '===== Repeat =====\nTwin\n===== Repeat =====\nTwin\n')
    if step=='optout':
        h.pm.load_plugin('zimfold')
        h.pm['zimfold'].preferences['remember']=False
    h.launch()
    m=h.ext.model
    path=m.path
    assert path and h.tmp/'XDG_CACHE_HOME' in path.parents
    if step=='seed':
        for line in (14,11,26):
            m.toggle(line)
        m=goto('Duplicates')
        m.toggle(1)
        m.toggle(7)
        m=goto('Lists')
        for line in (5,4,17,23):
            m.toggle(line)
        h.win.close()  # deliberately no delay for the final cache write
        assert path.exists() and m.path.exists()
        assert 'Shot noise' not in path.read_text() and 'Detector' not in m.path.read_text()
        print('PASS  Immediate exit flushes local, hashed fold records outside the notebook')
        return
    if step=='reopen':
        assert set(m.marks)=={11,14,26},m.marks
        assert 'Measure the temporal' not in h.visible()
        assert m.hidden and all(not w.get_mapped() for w in m.hidden)
        m.toggle(11)
        assert 'Measure the temporal' in h.visible() and '10,000 electrons' not in h.visible()
        m.toggle(11)
        print('PASS  Headings, hidden table and nested child folds survive a process restart')
        m=goto('Duplicates')
        assert set(m.marks)=={1,7},m.marks
        assert 'Alpha' not in h.visible() and 'Beta' in h.visible()
        print('PASS  Same-label and identical branches reopen correctly on an unchanged page')
        m=goto('Lists')
        assert set(m.marks)=={4,5,17,23},m.marks
        m.toggle(4)
        assert 'Illumination' in h.visible() and 'Fix the exposure' not in h.visible()
        assert 'Subtract the offset' not in h.visible() and 'Collect dark' not in h.visible()
        print('PASS  Restart restores nested bullets, numbered items and checkbox branches')
    if step=='independent':
        assert not m.marks and not path.exists()
        assert not goto('Lists').marks
        print('PASS  A second notebook with identical names has independent state')
    if step=='optout':
        assert not m.marks
        orig=path.read_bytes()
        m.toggle(4)
        goto('Lists')
        assert path.read_bytes()==orig
        h.ext.plugin.preferences['remember']=True
        print('PASS  Opting out ignores saved folds and leaves the previous cache untouched')
    if step=='changed':
        assert set(m.marks)=={12,15},m.marks
        assert 'Compare the saturation' in h.visible()
        print('PASS  Inserting lines preserves matches, a renamed heading stays open')
        m.expand_all()
        m=goto('Duplicates')
        assert set(m.marks)=={3},m.marks
        assert 'Beta' in h.visible() and 'Alpha' not in h.visible() and h.visible().count('Twin')==2
        print('PASS  Duplicate headings follow distinct bodies, ambiguous twins stay open after edits')
    if step=='reset':
        assert not m.marks and not path.exists()
        print('PASS  Expand All removes saved folds for just this page')
        h.win.close()
        path.write_text('{invalid')
        return
    if step=='corrupt':
        assert not m.marks
        m.toggle(4)
    if step=='repaired':
        assert set(m.marks)=={4}
        print('PASS  Invalid local data opens expanded and the next fold repairs the cache')
    h.win.close()
    h.pump(60)
    assert not h.dialogs


if __name__=='__main__':
    if len(sys.argv)==1: main()
    else: worker(sys.argv[1])
