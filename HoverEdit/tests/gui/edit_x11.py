"""Transactional inline editing on a dedicated Xvfb server, Zim 0.77.2."""
import gc, os, shutil, weakref
from pathlib import Path
import gui_integration as g
from nested_x11 import move, key, click, point, text, process, lib, display, Gdk
from zim.notebook import Path as ZPath
from gi.repository import Gtk

root = Path(g.NB_DIR)
demo = Path(__file__).resolve().parents[2]/'HeadingDemo'
shutil.copytree(demo, root, dirs_exist_ok=True)
header = 'Content-Type: text/x-zim-wiki\nWiki-Format: zim 0.6\n\n'
def put(page, body):
    Path(g.page_file(page)).write_text(header+body,encoding='utf-8')
put('Repeated', '====== Repeated ======\n'+'↳ [[Lab record#he-76dd4fa627b141ac|Reference]]\n'*2)
put('Items','====== Items ======\n===== Signal =====\nInitial body.\n==== Child ====\nChild text.\n===== Stop =====\nOther.\n')
put('Tray','====== Tray ======\n↳ [[Items#signal|Signal]]\n↳ [[#tray|Same page]]\n↳ [[Items]]\n')
put('Code','====== Code ======\n===== Snippet =====\nBefore\n'+"'''\nprint(12)\n'''\nAfter\n")
put('Codes','====== Codes ======\n↳ [[Code#snippet|Snippet]]\n')
ctrl,shift=Gdk.KEY_Control_L,Gdk.KEY_Shift_L


def press(btn):
    win = btn.get_toplevel()
    x,y = btn.translate_coordinates(win,0,0)
    _,a,b = win.get_window().get_origin()
    move(x+a+btn.get_allocated_width()//2,y+b+btn.get_allocated_height()//2,120)
    click()
    process(310)


def append(d, content):
    with d.buf.user_action:
        d.buf.place_cursor(d.buf.get_end_iter())
        d.buf.insert_at_cursor(content)


def cancel(c):
    c.draft.cancel()
    if c.draft:
        c.draft.cancel()
    process(330)
    assert c.draft is None


def run():
    shutil.copytree(os.environ['ZIMFOLD_SOURCE'], Path(g.PLUGIN_DST).parent/'zimfold')
    g.PluginManager.load_plugin('zimfold')
    ctx=g.Context()
    from zim.plugins.hoveredit.recovery import recovery_folder
    from zim.plugins.hoveredit.revision import Refused
    ctx.window.resize(1070,920)
    process(650)
    v=ctx.session.inline
    def go(name):
        move(1530,940)
        ctx.window.open_page(ZPath(name))
        process(580)
        return list(v.cards.values())
    def start(c):
        c.begin_edit()
        process(160)
        assert c.draft and ctx.window.get_focus() is c.draft.tv, c.title.get_text()
        return c.draft

    cards=go('Stable blocks')
    host=ctx.host.textview.get_buffer()
    host_copy=g.read('Stable blocks')
    orig=g.read('Lab record')
    c=cards[1]
    press(c.edit_button)
    d=c.draft
    assert d and not d.raw and ctx.window.get_focus() is d.tv
    key(Gdk.KEY_End,ctrl)
    for k in ' test':
        key(ord(k))
    assert d.value().endswith(' test') and 'test' not in g.read('Lab record')
    key(Gdk.KEY_z,ctrl)
    assert not d.value().endswith('test')
    key(Gdk.KEY_z,ctrl,shift)
    assert d.value().endswith('test')
    key(Gdk.KEY_s,ctrl)
    process(360)
    assert not c.draft and 'gain. test {{id:' in g.read('Lab record')
    assert c.body.get_text().endswith('test') and c.undo_button.get_mapped()
    assert g.read('Stable blocks')==host_copy and not host.get_modified()
    print('PASS  Pointer, typing, local Ctrl+Z and redo, Ctrl+S and untouched host.')
    press(c.undo_button)
    assert g.read('Lab record')==orig and not c.last_save
    print('PASS  Undo Save restores the original wiki text, including formatting and ID.')
    d=start(c)
    a=text(d.buf).index('gain')
    d.buf.select_range(d.buf.get_iter_at_offset(a),d.buf.get_iter_at_offset(a+4))
    key(Gdk.KEY_b,ctrl)
    assert '**gain**' in d.value(),d.value()
    key(Gdk.KEY_Escape)
    assert c.draft is d and d.confirm
    key(Gdk.KEY_Escape)
    process(300)
    assert not c.draft and g.read('Lab record')==orig
    print('PASS  Ctrl+B applies to the selected draft text. Double Escape discards without a write.')
    item=cards[2]
    d=start(item)
    append(d,'\nNew bullet')
    d.save()
    assert item.draft and 'one line' in d.status.get_text()
    d.buf.undostack.undo()
    append(d,' Repeat.')
    d.save()
    process(350)
    assert '* Acquire **32 dark frames** at the same sensor temperature. Repeat. {{id:' in g.read('Lab record')
    item.undo_save();process(270)
    assert orig==g.read('Lab record')
    print('PASS  A list edit preserves its prefix, ID and siblings. A pasted second line is rejected.')
    head=cards[0]
    d=start(head)
    append(d,'\nCheck the integration time.')
    d.save();process(320)
    assert 'Check the integration time.' in head.body.get_text() and g.read('Lab record')==orig.replace('**20**.', '**20**.\nCheck the integration time.')
    head.undo_save();process(300)
    assert orig==g.read('Lab record')
    print('PASS  Multiline section save and undo preserve the heading, adjacent sections and links.')
    one,two=go('Repeated')
    d=start(one);append(d,' First.')
    other=start(two);append(other,' Second.')
    d.save();process(350)
    other.save()
    assert two.draft is other and 'changed' in other.status.get_text() and other.value().endswith('Second.')
    assert 'First.' in g.read('Lab record') and 'Second.' not in g.read('Lab record')
    cancel(two)
    assert 'First.' in two.body.get_text()
    one.undo_save();process(310)
    assert 'First.' not in two.body.get_text()
    print('PASS  Competing copies reject a stale save and keep its text. Other cards resynchronize.')
    c,same,whole=go('Tray')
    assert not same.edit_button.get_visible() and not whole.edit_button.get_visible()
    d=start(c)
    append(d,'\n===== Escaped =====\nOops')
    d.save()
    assert c.draft and 'Escaped' not in g.read('Items')
    cancel(c)
    print('PASS  Same-page and whole-page cards stay read-only. Adding a sibling heading is refused.')
    d=start(c)
    append(d,' Unwritten draft.')
    source=Path(g.page_file('Items'))
    st=source.stat()
    original=source.read_bytes()
    source.write_bytes(original.replace(b'Other.',b'Fresh.'))
    os.utime(source,ns=(st.st_atime_ns,st.st_mtime_ns))
    d.save()
    assert 'changed' in d.status.get_text() and b'Fresh.' in source.read_bytes() and 'Unwritten' in d.value()
    source.write_bytes(original)
    cancel(c)
    print('PASS  Full file digest blocks an external edit even with identical size and timestamp.')
    d=start(c);append(d,' Never lost.')
    f=c.target.page.source_file
    old=f.writelines_with_etag
    def fail(*args):
        raise OSError('simulated disk full')
    f.writelines_with_etag=fail
    try:
        d.save()
        assert c.draft and 'failed' in d.status.get_text() and original==source.read_bytes()
        assert not c.target.page.modified and d.value().endswith('Never lost.')
    finally:
        f.writelines_with_etag=old
    d.save(); process(380)
    assert not c.draft and 'Never lost.' in g.read('Items')
    print('PASS  Simulated write failure leaves the disk unchanged and the draft available for retry.')
    source.write_bytes(source.read_bytes().replace(b'Other.', b'Changed again.'))
    c.undo_save()
    assert 'Changed again.' in g.read('Items') and 'Never lost.' in g.read('Items')
    print('PASS  A later source change also blocks Undo Save.')
    c=go('Stable blocks')[1]
    d=start(c);append(d,' Recover this.')
    go('Materials')
    folder=Path(recovery_folder())
    assert len(list(folder.glob('inline-*.json')))==1 and g.read('Lab record')==orig
    c=go('Stable blocks')[1]
    d=start(c)
    assert d.value().endswith('Recover this.') and d.path and not d.conflict
    d.save();process(350)
    assert not list(folder.glob('inline-*.json')) and 'Recover this.' in g.read('Lab record')
    c.undo_save();process(350)
    print('PASS  Leaving recovers a draft outside the notebook. Reopening and saving cleans up recovery.')
    d=start(c);append(d,' Guard me.')
    ctx.prefs['enable_editing']=False
    d.save()
    assert c.draft is d and g.read('Lab record')==orig and not d.save_button.get_sensitive()
    ctx.prefs['enable_editing']=True
    cancel(c)
    print('PASS  Disabling editing while typing blocks a commit.')
    eq,fig=go('Home')
    media=g.snapshot(str(root/'Noise_Physics'))
    for c in (eq,fig):
        d=start(c)
        assert not d.raw and '\ufffc' in d.buf.get_slice(*d.buf.get_bounds(),True)
        append(d,' Verified.')
        d.save();process(450)
        assert c.draft is None and 'Verified.' in c.body.get_text() and c.images[0]
        c.undo_save();process(420)
    assert media==g.snapshot(str(root/'Noise_Physics'))
    print('PASS  Formatted drafts preserve saved equations and graphs with unchanged attachment bytes and times.')
    c=go('Codes')[0]
    d=start(c)
    assert d.raw
    append(d,' Code note.')
    d.save();process(340)
    assert 'Code note.' in g.read('Code')
    print('PASS  A verbatim block uses the wiki-text fallback.')
    go('Home')
    s=g.nested(ctx,'Stable blocks')
    process(390)
    child=s.child.inline
    c=list(child.cards.values())[1]
    s.controller.popup_activated()
    d=start(c)
    append(d,' From popup.')
    key(Gdk.KEY_Return,ctrl);process(420)
    assert 'From popup.' in g.read('Lab record') and s.is_visible()
    c.undo_save();process(300)
    assert g.read('Lab record')==orig
    assert s.controller.request_close()
    print('PASS  Ctrl+Enter in a card inside a popup saves only the linked source.')
    c=go('Stable blocks')[1]
    d=start(c)
    append(d,' Interrupted.')
    g.PluginManager.remove_plugin('hoveredit');process(330)
    assert list(folder.glob('inline-*.json')) and g.read('Lab record')==orig
    print('PASS  Turning off the plugin protects an interrupted draft without saving the source.')
    ctx.window.close();process(180)
    assert not g.DIALOGS,g.DIALOGS

if __name__=='__main__':
    try: run()
    finally:
        lib.XCloseDisplay(display)
        shutil.rmtree(g.TMP,ignore_errors=True)
