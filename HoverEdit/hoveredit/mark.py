# SPDX-License-Identifier: GPL-2.0-or-later
"""Explicit source-side marking. Never save a second page behind a link picker."""
import os
from gi.repository import Gtk, Pango


def identify(buf, line):
    """Return display text, existing ID and any reason this line cannot be marked."""
    a, z = buf.get_line_bounds(line)
    level, _ = buf.get_heading(line)
    start = a.copy()
    buf.iter_forward_past_bullet(start)
    text = start.get_text(z).strip()
    if not text or text.startswith('↳ ') or any(getattr(t, 'zim_tag', '') == 'pre'
                                               or t.props.invisible for t in a.get_tags()):
        return '', None, 'Choose a visible heading, paragraph or list item with text.'
    ids = [name for it, name in buf.iter_anchors_for_range(a, z) if buf.get_anchor_data(it)]
    if level and line + 1 < buf.get_line_count():
        lo, hi = buf.get_line_bounds(line + 1)
        if not lo.get_text(hi).strip():
            ids.extend(name for it, name in buf.iter_anchors_for_range(lo, hi) if buf.get_anchor_data(it))
    if ids:
        counts = [name for _, name in buf.iter_anchors_for_range(*buf.get_bounds())]
        for name in ids:
            if counts.count(name) == 1:
                return text, name, None
        return text, None, 'Duplicate ID on this page. Remove the copied anchor before marking again.'
    # Block objects are serialized separately by Zim. Attaching an ID after
    # a table, for instance, would create an unrelated line.
    it = a.copy()
    while True:
        match = it.forward_search('\ufffc', Gtk.TextSearchFlags(0), z)
        if not match:
            break
        pos, it = match
        obj = pos.get_child_anchor()
        if obj and not getattr(obj, 'is_inline', False):
            return text, None, 'Choose a line without a table or block object.'
    return text, None, None


def add_id(buf, line, name):
    """Keep the anchor outside inline styling and links in Zim's serializer."""
    a = buf.get_iter_at_line(line)
    tags = [t for t in a.get_tags() if getattr(t, 'zim_tag', None) in ('li', 'h', 'div')]
    z = a.copy()
    if not z.ends_line():
        z.forward_to_line_end()
    with buf.user_action:
        buf.place_cursor(z)
        buf.set_editmode(tags)
        buf.insert_at_cursor(' ')
        buf.insert_anchor_at_cursor(name)


class MarkDialog(Gtk.Dialog):
    def __init__(self, pv, text, name, existing, error):
        super().__init__(title='Mark Stable Block', transient_for=pv.get_toplevel(),
                         modal=True, destroy_with_parent=True)
        self.set_default_size(490, -1)
        box = self.get_content_area()
        box.set_border_width(18)
        box.set_spacing(10)
        if text:
            label = Gtk.Label(label=text, xalign=0)
            label.set_ellipsize(Pango.EllipsizeMode.END)
            label.set_max_width_chars(55)
            box.pack_start(label, False, False, 0)
        if not error:
            link = Gtk.Label(label=':' + pv.page.name + '#' + name, xalign=0)
            link.set_selectable(True)
            link.set_ellipsize(Pango.EllipsizeMode.MIDDLE)
            link.get_style_context().add_class('dim-label')
            box.pack_start(link, False, False, 0)
        if existing or error:
            self.add_button('_Close', Gtk.ResponseType.CLOSE)
            self.set_default_response(Gtk.ResponseType.CLOSE)
            message = error or 'This block already has a stable ID. Find it with Ctrl+Shift+H and @@.'
        else:
            self.add_button('_Cancel', Gtk.ResponseType.CANCEL)
            self.add_button('_Mark block', Gtk.ResponseType.OK)
            self.set_default_response(Gtk.ResponseType.OK)
            message = ('Add a Zim anchor at the end of this line. Keep the ¶ marker when editing or moving it. '
                       'After saving, use Ctrl+Shift+H and @@ to find this block.')
        info = Gtk.Label(label=message, xalign=0)
        info.set_line_wrap(True)
        info.set_max_width_chars(54)
        box.pack_start(info, False, False, 0)


def mark_block(pv, valid):
    page, tv = pv.page, pv.textview
    buf = tv.get_buffer()
    def writable():
        return (valid() and pv.page is page and tv.get_buffer() is buf and tv.get_editable()
                and not pv.readonly and not pv.notebook.readonly and not page.readonly)
    if not writable():
        return False
    line = buf.get_insert_iter().get_line()
    bounds = buf.get_selection_bounds()
    text, existing, error = identify(buf, line)
    if bounds and bounds[0].get_line() != bounds[1].get_line():
        text, existing, error = '', None, 'Place the cursor on a single line first.'
    # Some bundled Windows runtimes omit uuid. Eight random bytes preserve
    # the existing he- prefix and 16 lowercase hex digits without that import.
    name = existing or 'he-' + os.urandom(8).hex()
    dialog = MarkDialog(pv, text, name, existing, error)
    changed = []
    handler = buf.connect('changed', lambda *_: changed.append(True))
    try:
        dialog.show_all()
        response = dialog.run()
        if existing or error or response != Gtk.ResponseType.OK or not writable():
            return False
        if changed or identify(buf, line) != (text, None, None) or buf.find_anchor(name) is not None:
            tv.error_bell()
            return False
        add_id(buf, line, name)
        pv.scroll_cursor_on_screen()
        return True
    finally:
        buf.disconnect(handler)
        dialog.destroy()
        if writable():
            tv.grab_focus()
