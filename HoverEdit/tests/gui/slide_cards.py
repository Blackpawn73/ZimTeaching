"""Run only with the separate ZimSlides source directory available."""
from pathlib import Path
import shutil, os
import gui_integration as g
from zim.notebook import Path as ZPath

def run():
    demo = Path(__file__).resolve().parents[2]/'HeadingDemo'
    shutil.copytree(demo,g.NB_DIR,dirs_exist_ok=True)
    shutil.copytree(os.environ['ZIMSLIDES_SOURCE'],Path(g.PLUGIN_DST).parent/'zimslides')
    Path(g.page_file('Class')).write_text(
        'Content-Type: text/x-zim-wiki\nWiki-Format: zim 0.6\n\n====== Lesson ======\n'
        'BEGIN SLIDE: Signal\n↳ [[Lab record#he-76dd4fa627b141ac|Reference]]\nEND SLIDE\n',encoding='utf-8')
    ctx=g.Context()
    g.PluginManager.load_plugin('zimslides')
    from zim.plugins.zimslides import SlidesExtension
    ctx.window.open_page(ZPath('Class'))
    g.process(450)
    before=g.snapshot(g.NB_DIR)
    original=next(iter(ctx.session.inline.cards.values()))
    assert original.edit_button.get_mapped()
    ext=g.find_extension(ctx.host,SlidesExtension)
    ext.present_slides()
    g.process(640)
    c=next(iter(ext.showing.hover.inline.cards.values()))
    assert c.get_mapped() and '3 electrons' in c.body.get_text()
    assert not c.edit_button.get_visible()
    c.begin_edit()
    assert not c.draft
    ext.showing.destroy()
    g.process(270)
    assert before==g.snapshot(g.NB_DIR) and original.edit_button.get_mapped()
    print('PASS  The same live card can be edited in the main editor but stays read-only inside ZimSlides.')
    ctx.window.close()
    g.process(100)
try:run()
finally:shutil.rmtree(g.TMP,ignore_errors=True)
