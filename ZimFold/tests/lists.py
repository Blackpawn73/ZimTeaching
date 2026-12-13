"""List and checkbox folding with native X11 mouse and keyboard events."""
import pointer as p
from pointer import h,Gtk,Gdk,process,press,arrow,key,ctrl,shift
from zim.gui.pageview.find import FindQuery


def verify_arrow(title):
    button = arrow(title)
    assert button.get_mapped() and button.icon.get_mapped()
    icon = button.icon
    # Inspect displayed pixels, not just the Gtk.Image property.
    win = h.win.get_window()
    x,y = icon.translate_coordinates(h.win,0,0)
    width,height = icon.get_allocated_width(),icon.get_allocated_height()
    pixels = Gdk.pixbuf_get_from_window(win,x,y,width,height)
    rgb = pixels.get_pixels()
    rows = (rgb[i:i+3] for i in range(0,len(rgb)-2,pixels.get_n_channels()))
    assert sum(blue-red>85 and blue-green>35 for red,green,blue in rows)>72, title
    r = h.tv.get_iter_location(h.ext.model.buf.get_iter_at_line(button.fold_key[0].line))
    _, target_y = h.tv.buffer_to_window_coords(Gtk.TextWindowType.WIDGET,r.x,r.y)
    _, line_y = h.tv.translate_coordinates(h.win,0,target_y)
    assert abs(y + height/2 - line_y - r.height/2) < 3, (title,y,line_y)


def run():
    h.launch()
    h.win.open_page(h.PagePath('Lists'))
    process(350)
    m=h.ext.model
    b=m.buf
    f=h.folder/'Lists.txt'
    initial=f.read_bytes()
    orig=b.get_parsetree().tostring()
    assert [(s.line,s.end) for s in m.items if s.kind=='list']==[(4,9),(5,8),(9,12),(15,20),(17,20),(23,26),(26,29)]
    for title in ('Photon transfer','Camera setup','Illumination','Calibrate the sensor','Measure noise','1. Prepare data'):
        verify_arrow(title)
    print('PASS  Blue pixels and alignment verified on headings, bullets, checkboxes and numbers')
    press('Illumination')
    assert 'Fix the exposure' not in h.visible() and 'Sensor temperature' in h.visible()
    verify_arrow('Illumination')
    press('Camera setup')
    assert 'Illumination' not in h.visible() and 'Acquisition' in h.visible()
    press('Photon transfer')
    press('Photon transfer')
    press('Camera setup')
    assert 'Illumination' in h.visible() and 'Keep the source' not in h.visible()
    print('PASS  Branch state survives folding and reopening both a parent bullet and a heading')
    press('Measure noise')
    press('Calibrate the sensor')
    assert 'Check the gain' not in h.visible() and 'Archive results' in h.visible()
    press('Calibrate the sensor')
    assert 'Measure noise' in h.visible() and 'Collect dark' not in h.visible()
    press('1. Prepare data')
    assert 'Subtract the offset' not in h.visible() and 'Fit the curve' in h.visible()
    assert orig==b.get_parsetree().tostring() and not h.pv.page.modified
    print('PASS  Folding tasks and numbered lists preserves siblings, numbering and check states')
    b.place_cursor(b.get_iter_at_line(8))
    key(Gdk.KEY_BackSpace)
    assert 5 not in m.marks and orig==b.get_parsetree().tostring()
    b.place_cursor(b.get_iter_at_line(6))
    key(Gdk.KEY_space,ctrl,shift)
    assert 5 in m.marks and 4 not in m.marks
    key(Gdk.KEY_F7,ctrl,shift)
    assert len(m.marks)==10 and 'Acquisition' not in h.visible()
    b.place_cursor(b.get_start_iter())
    assert b.find_next(FindQuery('Calculate the RMS'))
    process()
    assert 'Calculate the RMS' in h.visible() and 'Camera setup' not in h.visible()
    key(Gdk.KEY_F8,ctrl,shift)
    assert not m.marks and f.read_bytes()==initial
    print('PASS  Backspace guard, keyboard toggle, collapse all, nested search and expand all')
    h.ext.zimfold_lists()
    process()
    assert len(m.marks)==7 and 'Acquisition' in h.visible()
    assert 'Check the gain' not in h.visible() and 'Prepare data' in h.visible()
    assert 'Subtract the offset' not in h.visible() and 'Measure noise' not in h.visible()
    h.ext.zimfold_expand()
    process()
    print('PASS  Collapse List Branches shows top-level bullets under their headings')
    h.win.resize(740,440)
    process(320)
    adj=h.tv.get_vadjustment()
    adj.set_value(adj.get_upper()-adj.get_page_size())
    process(400)
    verify_arrow('2. Fit the curve')
    press('2. Fit the curve')
    assert 'Estimate conversion' not in h.visible()
    press('2. Fit the curve')
    assert 'Estimate conversion' in h.visible()
    print('PASS  Click targets and blue button pixels follow scrolling and resize')
    h.win.open_page(h.PagePath('Home'))
    process(270)
    verify_arrow('Pixel architecture')
    h.win.open_page(h.PagePath('Lists'))
    process(300)
    h.tv.get_vadjustment().set_value(0)
    process(300)
    verify_arrow('Camera setup')
    assert f.read_bytes()==initial
    print('PASS  Buttons reappear after page switches, with no file changes')
    m=h.ext.model
    b=m.buf
    with b.user_action:
        assert b.set_indent(12,1,interactive=True)
    process(280)
    assert next(s for s in m.items if s.line==9).end==13
    h.pv.undo()
    process(270)
    assert next(s for s in m.items if s.line==9).end==12
    print('PASS  Editing indentation and undo refresh the fold ranges')
    h.win.resize(960,800)
    process(310)
    adj=h.tv.get_vadjustment()
    adj.set_value(0)
    process(320)
    press('Illumination')
    press('1. Prepare data')
    press('Measure noise')
    r=h.tv.get_iter_location(b.get_iter_at_line(15))
    x,y=h.tv.buffer_to_window_coords(Gtk.TextWindowType.WIDGET,r.x+6,r.y+8)
    x,y=h.tv.translate_coordinates(h.win,x,y)
    _,ox,oy=h.win.get_window().get_origin()
    old=b.get_bullet(15)
    p.move(ox+x,oy+y)
    p.click()
    process(250)
    assert old!=b.get_bullet(15)
    h.pv.save_changes()
    body=f.read_text()
    assert 'Collect dark frames' in body and 'Exclude hot pixels' in body and 'Fix the exposure time' in body
    assert 5 in m.marks and 23 in m.marks
    print('PASS  A real checkbox click changes task state and saving retains hidden list content')
    h.win.close()
    process(160)
    assert not h.dialogs
if __name__=='__main__':
    try: run()
    finally: p.lib.XCloseDisplay(p.display)
