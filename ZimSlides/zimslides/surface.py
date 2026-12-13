# SPDX-License-Identifier: GPL-2.0-or-later
"""Private display buffers keep the source page, undo manager and cursor separate."""
from gi.repository import Gtk, GObject, Pango
from .deck import Heading
from .theme import CLASSIC
from zim.gui.pageview.textview import TextView
from zim.gui.pageview.textbuffer import TextBuffer


class SlideBuffer(TextBuffer):
    def __init__(self, notebook, page, parts, scale, width, theme=CLASSIC, heading_scale=1.):
        super().__init__(notebook, page)
        self.theme = theme
        self.image_scale = scale
        self.limit = width
        for i, part in enumerate(parts):
            if part is None:
                continue
            if i and self.get_char_count():
                if not self.get_end_iter().starts_line():
                    self.insert_at_cursor('\n')
                self.insert_at_cursor('\n')
            for run in (part if isinstance(part, tuple) else (part,)):
                if not self.get_end_iter().starts_line():
                    self.insert_at_cursor('\n')
                if isinstance(run, Heading):
                    start = self.get_char_count()
                    self.set_editmode([])
                    self.insert_at_cursor(run.title + '\n')
                    self.apply_tag_by_name('style-h%d' % run.level,
                                           self.get_iter_at_offset(start),self.get_end_iter())
                    self.set_editmode([])
                else:
                    self.insert_parsetree_at_cursor(run.copy())
        self.undostack.clear_undostack()
        self.place_cursor(self.get_start_iter())
        self.set_modified(False)
        if theme.name != 'Classic':
            # Override foreground styling only in the presentation buffer.
            for name in ('strong','emphasis','mark','strike','code','pre','sub','sup'):
                tag = self.get_tag_table().lookup('style-' + name)
                if tag and tag.props.foreground_set:
                    tag.props.foreground = theme.text
        for level in range(1,7):
            tag = self.get_tag_table().lookup('style-h%d' % level)
            if tag:
                tag.props.foreground = theme.ink('#0a6266' if level <= 2 else '#36536a', theme.heading)
                if theme.small_caps:
                    tag.props.variant = Pango.Variant.SMALL_CAPS
                tag.props.family = theme.fonts.heading.family
                tag.props.scale = heading_scale * (1.24, 1.15, 1.02, 1., 1., 1.)[level-1]
                tag.props.underline = Pango.Underline.NONE
                tag.props.weight = 700

    def _create_link_tag(self, *args, **kw):
        tag = super()._create_link_tag(*args, **kw)
        tag.props.foreground = self.theme.ink('#006d78')
        tag.props.underline = Pango.Underline.SINGLE
        return tag

    def _create_tag_tag(self, *args, **kw):
        tag = super()._create_tag_tag(*args, **kw)
        if self.theme.name != 'Classic':
            tag.props.foreground = self.theme.text
        return tag

    def insert_anchor_at_cursor(self, name):
        # The presenter never resolves a link against this temporary buffer.
        pass

    def insert_object_at_cursor(self, attrib, data):
        if str(attrib.get('type','')).startswith('image+') and attrib.get('src'):
            self.insert_image_at_cursor(None, **attrib)
        else:
            self.insert_at_cursor('[Embedded object · see source page]')

    def _insert_table_element_at_cursor(self, element):
        for row in element:
            if row.tag in ('thead','trow'):
                self.insert_at_cursor('    |    '.join(''.join(cell.itertext()) for cell in row) + '\n')

    def insert_image_at_cursor(self, file, src, **attrib):
        # Use the saved bitmap, including the PNG from Equation Editor.
        from gi.repository import GdkPixbuf
        try:
            image = file or self.notebook.resolve_file(src, self.page)
            path = image.path
            info, w, h = GdkPixbuf.Pixbuf.get_file_info(path)
            if not info or w <= 0 or h <= 0 or w*h > 32000000:
                raise ValueError('unsupported image')
            width = float(attrib.get('width') or w)
            if width <= 0:
                width = w
            if not attrib.get('width') and attrib.get('height'):
                width = w * float(attrib['height']) / h
            width = min(self.limit, max(1, round(width * self.image_scale)))
            pix = GdkPixbuf.Pixbuf.new_from_file_at_scale(path, width, -1, True)
            pix.zim_type = 'image'
            pix.zim_attrib = dict(attrib, src=src)
            self.insert_pixbuf(self.get_end_iter(), pix)
        except Exception:
            self.insert_at_cursor('[Image unavailable]')


class Surface(Gtk.Box):
    __gsignals__ = {
        'page-changed': (GObject.SignalFlags.RUN_LAST, None, (object,)),
        'readonly-changed': (GObject.SignalFlags.RUN_LAST, None, (bool,)),
    }
    readonly = True
    _readonly_set = True

    def __init__(self, source):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.notebook, self.page = source.notebook, source.page
        tv = self.textview = TextView(preferences=source.preferences)
        tv.set_editable(False)
        tv.set_cursor_visible(False)
        tv.set_name('slidebody')
        tv.set_left_margin(1)
        tv.set_right_margin(8)
        tv.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        scroll = self.scroll = Gtk.ScrolledWindow()
        # Let wrapped text shrink when a wide panel splits into two.
        scroll.set_policy(Gtk.PolicyType.EXTERNAL, Gtk.PolicyType.AUTOMATIC)
        scroll.add(tv)
        # A sibling rail keeps click and hover coordinates in the text view
        # independent of the width of the fold buttons.
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
        row.pack_start(scroll, True, True, 0)
        self.pack_start(row, True, True, 0)

    def grab_focus(self):
        self.textview.grab_focus()
