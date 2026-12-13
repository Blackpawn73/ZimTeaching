# SPDX-License-Identifier: GPL-2.0-or-later
"""At most two independently divided rows. Keep a fixed slot for each reveal."""
from gi.repository import Gtk
from .layout import Caption, Picture, style
from .surface import Surface, SlideBuffer
from .typography import css_font


class Panel(Gtk.Box):
    def __init__(self, source, theme):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.theme = theme
        self.surface = Surface(source)
        self.tv = self.surface.textview
        self.css = style(self.tv, '')
        self.picture = Picture(theme.paper)
        self.caption = self.text_caption = Caption()
        self.caption.set_xalign(.5)
        self.pack_start(self.surface, True, True, 0)
        self.pack_start(self.picture, True, True, 0)
        self.pack_end(self.caption, False, False, 0)
        self.hover = self.folds = None
        self.active = False

    def dismiss(self):
        if self.hover:
            self.hover.controller.link_leave()
            self.hover.controller.request_close()
            self.hover._recheck_href = None
            self.hover._buttons_down = False
        self.tv._cursor_link = None

    def display(self, position, spec, width, px, keep, factor):
        self.active = True
        self.show()
        step = position.step
        src = spec.image if spec and step >= spec.image_step else ''
        caption = spec.caption if spec else ''
        parts = (spec.parts if spec else position.slide.parts)[:step+1]
        # An empty slot reserves its width even before its first reveal.
        show_text = not spec or any(p is not None for p in parts)
        self.surface.set_visible(show_text)
        self.picture.display(self.surface.notebook,self.surface.page,src)
        self.caption = self.picture.legend if src else self.text_caption
        if src:
            self.text_caption.hide()
        else:
            self.picture.legend.hide()
        fonts = self.theme.fonts
        self.caption.display(caption,max(14,round(px*.73)),self.theme.ink('#215565'),width,above=6,
                             reserve=bool(caption) and step < spec.caption_step,family=fonts.body.family)
        # Base the heading hierarchy and inline pictures on the viewport,
        # independently of any explicit body size.
        image_scale = max(.45,px/20)
        heading_base = fonts.heading.size*factor/1.55 if fonts.heading.size else px
        px = fonts.body.pixels(factor,px)
        self.tv.set_pixels_below_lines(max(6,int(px*.36)))
        self.tv.set_pixels_inside_wrap(max(2,int(px*.12)))
        self.css.load_from_data(('textview, textview text {background:%s; color:%s; font: %dpx %s;}'
                                 'textview text selection {background:#146565; color:white;}' % (self.theme.paper,self.theme.text,px,css_font(fonts.body.family))).encode())
        offset = self.tv.get_vadjustment().get_value() if keep else 0
        buf = SlideBuffer(self.surface.notebook, self.surface.page, parts,
                          image_scale, max(80,width-44), self.theme, max(8,heading_base)/px)
        self.tv.set_buffer(buf)
        if self.folds:
            self.folds.restore(position.index,step)
        self.tv.get_vadjustment().set_value(offset)

    def retire(self):
        if self.active:
            self.tv.set_buffer(SlideBuffer(self.surface.notebook,self.surface.page,(),1.,100))
            self.picture.display(self.surface.notebook,self.surface.page,'')
            self.caption.set_text('')
            if self.folds:
                self.folds.key = None
        self.hide()
        self.active = False


class Panels(Gtk.Box):
    def __init__(self, source, theme):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, homogeneous=True)
        self.rows = []
        self.slots = []
        for y in range(2):
            row = Gtk.Box(homogeneous=True)
            self.rows.append(row)
            self.pack_start(row, True, True, 0)
            for x in range(2):
                panel = Panel(source,theme)
                self.slots.append(panel)
                row.pack_start(panel, True, True, 0)

    def focus(self):
        for slot in self.slots:
            if slot.active and slot.surface.get_visible():
                slot.surface.grab_focus()
                return

    def display(self, position, width, px, keep, factor):
        rows = position.slide.rows or ((None,),)
        self.set_spacing(max(12,round(px*.75)))
        for panel in self.slots:
            if panel.folds and panel.active:
                panel.folds.remember()
        for y,row in enumerate(self.rows):
            specs = rows[y] if y < len(rows) else ()
            row.set_visible(bool(specs))
            gap = max(18,round(px*1.12))
            row.set_spacing(gap)
            for x in range(2):
                panel = self.slots[y*2+x]
                if x < len(specs):
                    w = (width - (len(specs)-1)*gap)//len(specs)
                    font = max(14,round(px*.85)) if len(rows)>1 or len(specs)>1 else px
                    panel.display(position,specs[x],w,font,keep,factor)
                else:
                    panel.retire()
