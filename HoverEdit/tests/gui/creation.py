"""Creation and page-local insertion integration checks using real Zim dialogs."""
import os
import shutil
import sys
from pathlib import Path
import gui_integration as g
from zim.newfs import LocalFile

def menu(session):
    from zim.plugins.hoveredit.insertmenu import build_menu
    target = session.target
    return build_menu(session.editor.pageview, lambda key:session.insert_action(key,target))

def choose(session,key):
    m=menu(session)
    try:
        items=m.get_children()
        for row in list(items):
            if row.get_submenu():
                items.extend(row.get_submenu().get_children())
        item=next(i for i in items if getattr(i,'hoveredit_action',None)==key)
        item.activate()
        g.process(80)
        assert not session.popup.status.get_text().startswith('Insert failed'),session.popup.status.get_text()
    finally:
        m.destroy()

def native(session, key, dialogname, setup, cancel=False):
    seen=[]
    def answer(dialog):
        seen.append(type(dialog).__name__)
        if not cancel:
            setup(dialog)
            assert dialog.do_response_ok() is not False
        dialog.destroy()
    g.zim.gui.widgets.TEST_MODE_RUN_CB=answer
    try:
        choose(session,key)
        assert seen==[dialogname],seen
    finally:
        g.zim.gui.widgets.TEST_MODE_RUN_CB=g.dialog_cb

def text(node):
    buf=node.editor.pageview.textview.get_buffer()
    return buf.get_text(*buf.get_bounds(),True)

def draft(ctx,name):
    node=g.nested(ctx,'Research','+'+name)
    assert node._draft and node.editor.page.name=='Research:'+name, node.editor.page
    assert node.popup.insert_button.get_visible() and node.popup.body.get_visible()
    assert node.editor.pageview.textview.get_buffer().showing_template
    return node

def done(ctx):
    assert ctx.session.controller.request_close()
    g.process(90)

def run():
    equations='--equations' in sys.argv
    g.PluginManager.load_plugin('tableeditor')
    if equations:
        g.PluginManager.load_plugin('equationeditor')
    c=g.Context()
    before=g.snapshot(g.NB_DIR)
    node=draft(c,'Untouched')
    assert 'Untouched' in text(node)
    node.editor.pageview.textview.grab_focus()
    g.process(110)
    done(c)
    assert g.snapshot(g.NB_DIR)==before
    print('PASS  Nested draft uses Zim template, no file on focus and dismissal')
    node=draft(c,'Write Test')
    g.edit_node(node,'Unicode test Δλ 740 nm')
    done(c)
    assert 'Unicode test Δλ 740 nm' in g.read('Research:Write Test')
    node=g.nested(c,'Research','+Write Test')
    assert not node._draft and 'Unicode test Δλ 740 nm' in text(node)
    old=node.target
    done(c)
    print('PASS  Edit, close, save in correct namespace and reopen')
    node=draft(c,'Explicit')
    assert not node.insert_action('insert_line',old)
    node.editor.pageview.textview.grab_focus()
    c.key(g.Gdk.KEY_s, g.Gdk.ModifierType.CONTROL_MASK,widget=node.editor.pageview.textview)
    assert not node._draft and 'Explicit' in g.read('Research:Explicit')
    done(c)
    print('PASS  Ctrl+S explicitly saves the template, stale menu action rejected')
    c.prefs['enable_editing']=False
    node=g.nested(c,'Research','+No Write')
    assert node.popup.placeholder.get_visible() and not node.popup.insert_button.get_visible()
    assert not node.insert_action('insert_line',node.target)
    done(c)
    assert not os.path.exists(g.page_file('Research:No Write'))
    c.prefs['enable_editing']=True
    print('PASS  Read-only missing targets cannot create pages or insert')
    node=draft(c,'Linked')
    def populate(dialog):
        dialog.form['href']='+Subnote'
        dialog.form['text']='Child note'
    native(node,'insert_link','InsertLinkDialog',populate)
    assert 'Child note' in text(node)
    node.editor.pageview.textview.emit('link-enter',{'href':'+Subnote'})
    g.process(350)
    assert node.child._draft and node.child.editor.page.name=='Research:Linked:Subnote'
    g.edit_node(node.child,'relative link works')
    done(c)
    assert '+Subnote' in g.read('Research:Linked') and 'relative link works' in g.read('Research:Linked:Subnote')
    print('PASS  Native link insertion and creation of linked child from an unsaved parent')
    node=draft(c,'Check')
    choose(node,'insert_checkbox_list')
    node.editor.pageview.textview.get_buffer().insert_at_cursor('check signal')
    done(c)
    assert '[ ] check signal' in g.read('Research:Check')
    print('PASS  Native checkbox list saved')
    node=draft(c,'Formatted')
    buf=node.editor.pageview.textview.get_buffer()
    buf.insert_at_cursor('signal')
    end=buf.get_iter_at_mark(buf.get_insert())
    start=end.copy()
    start.backward_chars(6)
    buf.select_range(start,end)
    choose(node,'apply_format_strong')
    done(c)
    assert '**signal**' in g.read('Research:Formatted'),g.read('Research:Formatted')
    print('PASS  Format submenu applies bold to the selected draft text')
    node=draft(c,'Tabular')
    native(node,'object:table','EditTableDialog',lambda dialog: None)
    done(c)
    assert '| Column 1' in g.read('Research:Tabular'),g.read('Research:Tabular')
    print('PASS  Table Editor native table saved')
    node=draft(c,'Pictures')
    def image(d):
        d.set_file(LocalFile(str(Path(g.NB_DIR)/'Formatting'/'detector.png')))
        d.filechooser.get_extra_widget().set_active(True)
    native(node,'show_insert_image','InsertImageDialog',image)
    done(c)
    assert 'detector.png' in g.read('Research:Pictures')
    assert (Path(g.NB_DIR)/'Research'/'Pictures'/'detector.png').is_file()
    print('PASS  Image reference and attached image use the popup page')
    sample=Path(g.TMP)/'notes.csv'
    sample.write_text('a,b\n1,2\n')
    node=draft(c,'Data')
    native(node,'attach_file','AttachFileDialog',lambda d:d.set_file(LocalFile(str(sample))))
    done(c)
    assert 'notes.csv' in g.read('Research:Data')
    assert (Path(g.NB_DIR)/'Research'/'Data'/'notes.csv').read_bytes()==sample.read_bytes()
    print('PASS  Attachment and link saved under the correct page')
    node=draft(c,'Cancel')
    current=g.snapshot(g.NB_DIR)
    native(node,'object:table','EditTableDialog',None,True)
    if equations:
        native(node,'object:image+equation','ImageGeneratorDialog',None,True)
    done(c)
    assert current==g.snapshot(g.NB_DIR)
    print('PASS  Cancelling insert dialogs leaves the draft and files untouched')
    if equations:
        node=draft(c,'Energy')
        def equation(d):
            d.textview.get_buffer().set_text('E=mc^2')
            d.textview.get_buffer().set_modified(True)
        native(node,'object:image+equation','ImageGeneratorDialog',equation)
        done(c)
        assert 'equation.png' in g.read('Research:Energy'),g.read('Research:Energy')
        folder=Path(g.NB_DIR)/'Research'/'Energy'
        assert (folder/'equation.tex').read_text().strip()=='E=mc^2'
        assert (folder/'equation.png').read_bytes().startswith(b'\x89PNG')
        print('PASS  Equation plugin rendered LaTeX into a PNG and saved source under the new page')
    after=g.snapshot(g.NB_DIR)
    assert before['Home.txt']==after['Home.txt'] and before['Research.txt']==after['Research.txt']
    print('PASS  Main and parent pages preserved byte-for-byte, including timestamps')
    c.window.close()
    g.process(200)
if __name__=='__main__':
    try:
        run()
    finally:
        shutil.rmtree(g.TMP,ignore_errors=True)
