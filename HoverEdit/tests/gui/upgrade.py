import os,sys,shutil,zipfile
from pathlib import Path
sys.modules['uuid'] = None
here=Path.cwd()
root=here.parent/'dist'
profile=Path(os.environ['USER_PROFILE_TEST'])
plugins=profile/'xdg_data_home'/'zim'/'plugins'
plugins.mkdir(exist_ok=True,parents=True)
version=sys.argv[1]
if version=='0.9.5':
    shutil.copytree('HeadingDemo',profile/'book')
    shutil.copytree(Path(os.environ['ZIMFOLD_SOURCE']),plugins/'zimfold')
    archive=root/'HoverEdit-0.9.5-plugin-only.zip'
else:
    archive=root/'HoverEdit-0.11.3-plugin-only.zip'
    shutil.move(plugins/'hoveredit',profile/'backup')
with zipfile.ZipFile(archive) as z:
    assert all(f.startswith('hoveredit/') and '..' not in Path(f).parts for f in z.namelist())
    z.extractall(plugins)
for var in ('XDG_DATA_HOME','XDG_CONFIG_HOME','XDG_CACHE_HOME'):
    os.environ[var]=str(profile/var.lower())
    (profile/var.lower()).mkdir(exist_ok=True)
sys.path.insert(0,os.environ['ZIM_SOURCE'])
sys.argv[0]=sys.path[0]+'/zim.py'
import gi
gi.require_version('Gtk','3.0')
gi.require_version('Gdk','3.0')
from gi.repository import Gtk,GLib
from zim.newfs import LocalFolder
from zim.notebook import Notebook,Path as ZPath
from zim.plugins import PluginManager as pm,find_extension
from zim.gui.mainwindow import MainWindow
import zim.gui.widgets
def pump(ms):
    loop=GLib.MainLoop()
    GLib.timeout_add(ms,lambda:loop.quit())
    loop.run()
zim.gui.widgets.TEST_MODE=True
pm.load_plugin('hoveredit')
fold=pm.load_plugin('zimfold')
nb=Notebook.new_from_dir(LocalFolder(str(profile/'book')))
nb.index.check_and_update()
w=MainWindow(nb,page=ZPath('Home'))
w.init_uistate()
w.set_default_size(1100,860)
Gtk.Window.show_all(w)
Gtk.Window.present(w)
pump(1200)
import zim.plugins.hoveredit as he
assert he.__version__==version
s=find_extension(w.pageview,he.HoverEditPageViewExtension).session
pref=s.plugin.preferences
assert len(s.inline.cards)==2 and not w.pageview.textview.get_buffer().get_modified()
if version=='0.9.5':
    pref['hover_delay_ms']=650
    pump(200)
    print('PASS  0.9.5 loaded in a fresh profile with ZimFold and a custom delay')
else:
    assert pref['hover_delay_ms']==650,pref['hover_delay_ms']
    assert all(c.get_mapped() and c.images[0] for c in s.inline.cards.values())
    print('PASS  0.11.3 ZIP upgrade retained delay and ZimFold, rendered existing references and attachments')
    w.open_page(ZPath('Stable blocks'))
    pump(850)
    texts = [card.body.get_text().strip() for card in s.inline.cards.values()]
    assert len(texts)==3 and 'shot-noise-limited' in texts[0] and '3 electrons' in texts[1] and texts[2].startswith('• Acquire'), texts
    assert 'outside' not in texts[1] and 'Estimate' not in texts[2]
    print('PASS  Installed 0.11.3 resolves the included stable heading, paragraph and list item')
    card = list(s.inline.cards.values())[1]
    assert card.edit_button.get_mapped()
    card.begin_edit()
    pump(200)
    d = card.draft
    assert d and not d.raw
    d.buf.place_cursor(d.buf.get_end_iter())
    d.buf.insert_at_cursor(' Upgrade check.')
    d.save()
    pump(450)
    assert 'Upgrade check.' in card.body.get_text()
    card.undo_save()
    pump(450)
    assert 'Upgrade check.' not in card.body.get_text()
    print('PASS  Installed plugin saves and reverses a marked paragraph edit')
    w.open_page(ZPath('Materials'))
    pump(400)
    buf = w.pageview.textview.get_buffer()
    w.pageview.textview.grab_focus()
    buf.place_cursor(buf.get_iter_at_line(1))
    def accept():
        dialog = next(d for d in Gtk.Window.list_toplevels() if d.get_title() == 'Mark Stable Block')
        dialog.response(Gtk.ResponseType.OK)
        return False
    GLib.timeout_add(180, accept)
    find_extension(w.pageview, he.HoverEditPageViewExtension).hoveredit_mark_block()
    from zim.plugins.hoveredit.mark import identify
    import re
    assert re.fullmatch(r'he-[0-9a-f]{16}', identify(buf, 1)[1])
    w.pageview.undo()
    w.pageview.save_changes()
    assert identify(buf, 1)[1] is None
    print('PASS  Installed plugin can mark a heading and undo it with uuid unavailable')
w.close()
pump(240)
