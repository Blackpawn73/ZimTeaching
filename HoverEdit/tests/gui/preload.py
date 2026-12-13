"""Start Zim with plugins preloaded. Exercise all six levels."""
import gui_integration as g
import sys
import shutil
try:
    for name in ('pageindex','pathbar','tableeditor','toolbar','tableofcontents','hoveredit'):
        g.PluginManager.load_plugin(name)
    ctx = g.Context()
    ctx.prefs['max_depth'] = 6
    leaf = g.nested(ctx,'Research','+Image Sensors','+Readout Chain','Research:Fano Noise',
                    'Photon Detection','Research:Semiconductor Physics#bandgap')
    assert leaf.depth == 6 and leaf.editor.page.name == 'Research:Semiconductor Physics'
    print('PASS  Six previews from a preloaded plugin with Page Index, Path Bar, Table Editor, Tool Bar and Table of Contents enabled')
    g.edit_node(leaf,'sixth level edit')
    ctx.key(g.Gdk.KEY_Escape,g.Gdk.ModifierType.SHIFT_MASK,widget=leaf.editor.pageview.textview)
    assert 'sixth level edit' in g.read('Research:Semiconductor Physics')
    assert not ctx.visible()
    print('PASS  Level six edit persisted to the anchored page on Shift+Escape')
    ctx.window.close()
    g.process(200)
finally:
    shutil.rmtree(g.TMP,ignore_errors=True)
