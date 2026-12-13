# SPDX-License-Identifier: GPL-2.0-or-later
"""Presentation-only cover art, title typography and slide navigation."""
from .typography import css_font
from gi.repository import Gdk, GdkPixbuf, GLib, Gtk, Pango


def style(widget, rule):
    provider = Gtk.CssProvider()
    provider.load_from_data(rule.encode('utf8'))
    widget.get_style_context().add_provider(provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 30)
    return provider


class Caption(Gtk.Label):
    def __init__(self):
        super().__init__(xalign=0)
        # Automatic height-for-width in a two-column GtkBox can request a
        # window several screens high at the minimum width. Measure against
        # the actual column instead, including non-ASCII text and long words.
        self.set_ellipsize(Pango.EllipsizeMode.END)
        self.set_max_width_chars(1)
        self.css = style(self, '')

    def display(self, text, size, color, width, strong=False, above=0, below=0, lines=2, reserve=False, small_caps=False, family='Sans'):
        self.set_visible(bool(text))
        if not text:
            self.set_text('')
            return
        self.set_margin_top(above)
        self.set_margin_bottom(below)
        attrs = Pango.AttrList()
        if small_caps:
            attrs.insert(Pango.attr_variant_new(Pango.Variant.SMALL_CAPS))
        self.set_attributes(attrs)
        layout = self.create_pango_layout(text)
        layout.set_attributes(attrs)
        layout.set_width(max(40,int(width)-8)*Pango.SCALE)
        layout.set_wrap(Pango.WrapMode.WORD_CHAR)
        font = Pango.FontDescription()
        font.set_family(family)
        font.set_weight(Pango.Weight.BOLD if strong else Pango.Weight.NORMAL)
        minimum = min(size, max(13,int(size*.58)))
        while True:
            font.set_absolute_size(size*Pango.SCALE)
            layout.set_font_description(font)
            if layout.get_line_count() <= lines or size <= minimum:
                break
            size -= 1
        raw = text.encode('utf8')
        rows = [raw[line.start_index:line.start_index+line.length].decode('utf8').strip()
                for line in layout.get_lines_readonly()]
        if len(rows) > lines:
            rows = rows[:lines]
            rows[-1] = rows[-1].rstrip() + '…'
        if reserve:
            rows = [' '] * len(rows)
        self.set_tooltip_text(text if not reserve and layout.get_line_count() > lines else None)
        self.set_text('\n'.join(rows))
        self.css.load_from_data(('label {font: %s%dpx %s; color: %s;}' %
                                 ('bold ' if strong else '',size,css_font(family),color)).encode())


class Picture(Gtk.Layout):
    """Fit the entire bitmap in the available column without forcing a window size."""
    def __init__(self, paper):
        super().__init__()
        self.image = Gtk.Image()
        self.put(self.image, 0, 0)
        self.image.show()
        self.legend = Caption()
        self.legend.set_no_show_all(True)
        self.legend.set_xalign(.5)
        self.put(self.legend, 0, 0)
        self.path = self.last = None
        self.pending = None
        self.connect('size-allocate', self._schedule)
        self.connect('destroy', self._cancel)
        style(self, '* {background-color: %s;}' % paper)

    def display(self, notebook, page, src):
        path = None
        if src:
            try:
                path = notebook.resolve_file(src,page).path
            except Exception:
                pass
        if path != self.path:
            self.path, self.last = path, None
            self.image.clear()
        self.set_visible(bool(src))
        if src:
            self._schedule()

    def _cancel(self, *args):
        if self.pending:
            GLib.source_remove(self.pending)
            self.pending = None

    def _schedule(self, *args):
        # Wait until the column has its final allocation. Moving/scaling a
        # child inside the layout's allocate signal can leave it clipped.
        if self.pending is None:
            self.pending = GLib.idle_add(self._resize)

    def _resize(self):
        self.pending = None
        w,h = self.get_allocated_width(), self.get_allocated_height()
        if w < 32 or h < 32 or not self.get_visible():
            return
        if self.legend.get_visible():
            # Center the figure and caption together, even when a wide
            # landscape figure only uses part of a tall column.
            self.legend.set_size_request(w,-1)
            h = max(1,h - self.legend.get_preferred_height()[0])
        if self.last == (self.path,w,h):
            return
        self.last = self.path,w,h
        try:
            fmt, iw, ih = GdkPixbuf.Pixbuf.get_file_info(self.path)
            if not fmt or min(iw,ih) <= 0 or iw*ih > 32000000:
                raise ValueError('unsupported image')
            pix = GdkPixbuf.Pixbuf.new_from_file_at_scale(self.path, w,h,True)
            pix = pix.apply_embedded_orientation() or pix
            scale = min(1., w/pix.get_width(), h/pix.get_height())
            if scale < 1:
                pix = pix.scale_simple(max(1,round(scale*pix.get_width())),
                                       max(1,round(scale*pix.get_height())),
                                       GdkPixbuf.InterpType.BILINEAR)
            self.image.set_from_pixbuf(pix)
            self.move(self.image,(w-pix.get_width())//2,(h-pix.get_height())//2)
            self.move(self.legend,0,(h-pix.get_height())//2 + pix.get_height())
            self.set_tooltip_text(None)
        except Exception:
            self.image.set_from_icon_name('image-missing', Gtk.IconSize.DIALOG)
            self.move(self.image, max(0,w//2-24), max(0,h//2-24))
            self.move(self.legend,0,h)
            self.set_tooltip_text('Image unavailable. Check the original attachment.')


class Contents(Gtk.Dialog):
    """Show titles only. Body text, answers and unrevealed steps stay out."""
    def __init__(self, owner):
        super().__init__(title='Go to slide', transient_for=owner, modal=True,
                         destroy_with_parent=True)
        self.position = owner.position
        w,h = owner.get_size()
        self.set_default_size(min(680, int(.83*w)), min(480, int(.77*h)))
        self.add_button('_Cancel',Gtk.ResponseType.CANCEL)
        self.go = self.add_button('_Go to slide',Gtk.ResponseType.OK)
        self.set_default_response(Gtk.ResponseType.OK)
        content = self.get_content_area()
        content.set_border_width(16)
        content.set_spacing(12)
        self.query = Gtk.SearchEntry()
        self.query.set_placeholder_text('Find a slide by number or title')
        content.pack_start(self.query,False,False,0)
        self.store = Gtk.ListStore(int,str,str)
        view = self.view = Gtk.TreeView(model=self.store)
        view.set_headers_visible(False)
        view.set_enable_search(False)
        for i in (1,2):
            cell = Gtk.CellRendererText()
            cell.set_property('ypad',9)
            if i == 1:
                cell.set_property('foreground','#07847d')
                cell.set_property('weight',700)
            else:
                cell.set_property('ellipsize',Pango.EllipsizeMode.END)
            col = Gtk.TreeViewColumn('',cell,text=i)
            col.set_expand(i==2)
            view.append_column(col)
        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.NEVER,Gtk.PolicyType.AUTOMATIC)
        scroll.add(view)
        content.pack_start(scroll,True,True,0)
        view.connect('row-activated', self._accept)
        self.query.connect('changed', self.refresh)
        self.query.connect('activate', self._accept)
        self.query.connect('key-press-event',self._key)
        self.refresh()

    def refresh(self,*args):
        q = self.query.get_text().strip().casefold()
        self.store.clear()
        select = 0
        for i,slide in enumerate(self.position.slides):
            if q.isdecimal():
                if q.lstrip('0') != str(i+1):
                    continue
            elif not all(word in slide.title.casefold() for word in q.split()):
                continue
            if i == self.position.index and not q:
                select = len(self.store)
            self.store.append((i,'%02d   ' % (i+1),slide.title or 'Untitled slide'))
        self.go.set_sensitive(bool(len(self.store)))
        if len(self.store):
            self.view.set_cursor((select,))

    def _accept(self,*args):
        if self.selected() is not None:
            self.response(Gtk.ResponseType.OK)

    def selected(self):
        model,it = self.view.get_selection().get_selected()
        return model[it][0] if it is not None else None

    def _key(self,widget,event):
        if event.keyval == Gdk.KEY_Escape:
            self.response(Gtk.ResponseType.CANCEL)
            return True
        if event.keyval not in (Gdk.KEY_Up, Gdk.KEY_Down) or not len(self.store):
            return False
        path = self.view.get_cursor()[0]
        i = path.get_indices()[0] if path else 0
        delta = 1 if event.keyval == Gdk.KEY_Down else -1
        self.view.set_cursor((max(0,min(i+delta,len(self.store)-1)),))
        return True


class FigureChooser(Gtk.Dialog):
    """Offer the six possible layouts without a theme or icon dependency."""
    choices = (('Single figure',(1,)), ('Two across',(2,)), ('One over one',(1,1)),
               ('Two over one',(2,1)), ('One over two',(1,2)), ('Four figures',(2,2)))

    def __init__(self,parent):
        super().__init__(title='Insert Figure Slide',transient_for=parent,modal=True,
                         destroy_with_parent=True)
        self.add_button('_Cancel',Gtk.ResponseType.CANCEL)
        area = self.get_content_area()
        area.set_border_width(18)
        area.set_spacing(12)
        area.pack_start(Gtk.Label(label='Choose a slide layout',xalign=0),False,False,0)
        grid = Gtk.Grid(column_spacing=12,row_spacing=12,column_homogeneous=True)
        area.pack_start(grid,True,True,0)
        self.buttons = []
        for i,(name,rows) in enumerate(self.choices):
            button = Gtk.Button()
            self.buttons.append(button)
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=8)
            box.set_border_width(7)
            button.add(box)
            preview = Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=4,homogeneous=True)
            preview.set_size_request(134,74)
            for y,count in enumerate(rows):
                row = Gtk.Box(spacing=4,homogeneous=True)
                for x in range(count):
                    cell = Gtk.EventBox()
                    color = '#147c7c' if y==0 else '#34566d'
                    style(cell,'* {background: %s; border-radius: 2px;}' % color)
                    row.pack_start(cell,True,True,0)
                preview.pack_start(row,True,True,0)
            box.pack_start(preview,True,True,0)
            box.pack_start(Gtk.Label(label=name),False,False,0)
            button.connect('clicked',lambda b,number=i:self.response(number+1))
            grid.attach(button,i%3,i//3,1,1)
        tip = Gtk.Label(label='Insert an image or text on each blank line between markers.', xalign=0)
        area.pack_start(tip,False,False,0)
