# SPDX-License-Identifier: GPL-2.0-or-later
"""One full-screen presentation window with an optional native HoverEdit session."""
import logging
from gi.repository import Gdk, GLib, Gtk, Pango
from zim.plugins import PluginManager
from .deck import Position
from .layout import Caption, Picture, Contents, style
from .panels import Panels
from .typography import css_font

log = logging.getLogger('zim.plugins.zimslides')


def label(text, rule):
    w = Gtk.Label(label=text, xalign=0)
    w.set_ellipsize(Pango.EllipsizeMode.END)
    style(w, 'label {' + rule + '}')
    return w


class Presenter(Gtk.Window):
    def __init__(self, source, navigation, slides, cursor, theme):
        super().__init__(title='ZimSlides  ·  ' + source.page.basename)
        self.set_name('zimslides-stage')
        self.popup_style = Gtk.CssProvider()
        self.popup_screen = self.get_screen()
        Gtk.StyleContext.add_provider_for_screen(self.popup_screen, self.popup_style, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION+45)
        self.set_transient_for(source.get_toplevel())
        self.set_destroy_with_parent(True)
        self.set_default_size(1100, 700)
        self.navigation = navigation
        self.theme = theme
        self.position = Position(slides, cursor)
        self.zoom = 1.0
        self.is_full = True
        self.dark = False
        self.resize_timer = None
        self.dimensions = None
        self.closed = False
        self.connect('key-press-event', self._key)
        self.connect('destroy', self._destroyed)
        self.connect('size-allocate', self._resize)
        self.stack = Gtk.Stack()
        self.add(self.stack)
        self.black = Gtk.EventBox()
        style(self.black, '* {background-color: black;}')
        self.stack.add_named(self.black,'black')
        page = self.frame = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.stack.add_named(page,'slide')
        style(self, 'window {background: %s;}' % theme.paper)
        top = Gtk.Box(spacing=16)
        name = source.textview.get_buffer().get_heading(0)[1] or source.page.basename
        self.caption = label(name.upper() if theme.name == 'Classic' else name,
                             'font: bold 15px %s; color: %s; letter-spacing: 2px;' %
                             (css_font(theme.fonts.heading.family),theme.ink('#076f73',theme.heading)))
        if theme.small_caps:
            attrs = Pango.AttrList()
            attrs.insert(Pango.attr_variant_new(Pango.Variant.SMALL_CAPS))
            self.caption.set_attributes(attrs)
        top.pack_start(self.caption, True, True, 0)
        self.count = label('', 'font: bold 16px Monospace; color: %s;' % theme.ink('#40596c'))
        top.pack_end(self.count, False, False, 0)
        page.pack_start(top, False, False, 0)
        self.progress = Gtk.ProgressBar()
        style(self.progress, 'progressbar trough, progressbar progress {min-height: 4px; border: 0; border-radius: 0;} '
                             'progressbar trough {background: %s;} progressbar progress {background: %s;}' %
              (theme.ink('#dce5e4','#e5e5e5'), theme.ink('#07847d',theme.heading)))
        self.progress.set_margin_top(15)
        page.pack_start(self.progress, False, False, 0)
        self.columns = Gtk.Box()
        page.pack_start(self.columns, True, True, 0)
        self.copy = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.columns.pack_start(self.copy, True, True, 0)
        self.picture = Picture(theme.paper)
        self.columns.pack_start(self.picture, True, True, 0)
        self.accent = Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL)
        self.accent.set_halign(Gtk.Align.START)
        self.accent.set_size_request(70, 5)
        style(self.accent, 'separator {background: %s;}' % theme.ink('#07847d',theme.heading))
        self.copy.pack_start(self.accent, False, False, 0)
        self.title, self.subtitle, self.author = Caption(), Caption(), Caption()
        for field in (self.title,self.subtitle,self.author):
            self.copy.pack_start(field,False,False,0)
        self.panels = Panels(source,theme)
        self.primary = self.panels.slots[0]
        self.surface, self.tv = self.primary.surface, self.primary.tv
        self.copy.pack_start(self.panels, True, True, 0)
        self.footnote = Caption()
        self.footnote.set_ellipsize(Pango.EllipsizeMode.END)
        self.note_area = Gtk.Stack(homogeneous=True)
        self.note_space = Caption()
        self.note_area.add(self.footnote)
        self.note_area.add(self.note_space)
        page.pack_start(self.note_area,False,False,0)
        footer = self.controls = Gtk.Box(spacing=14)
        footer.set_margin_top(10)
        self.hint = label('', 'font: 15px Sans; color: %s;' % theme.ink('#476074'))
        footer.pack_start(self.hint, True, True, 0)
        for name, title, tip, fn in (
                ('contents', 'Slides', 'Find a slide (T)', self._contents),
                ('return_btn', 'Return', 'Return to the previous jump point (R)', self._return)):
            button = Gtk.Button.new_with_label(title)
            setattr(self,name,button)
            button.set_can_focus(False)
            button.set_tooltip_text(tip)
            button.connect('clicked',fn)
            style(button, 'button {background:%s; color:%s; border:0;} button:hover {background:%s;}' %
                  (theme.ink('#edf3f1','#f3f3f3'),theme.ink('#215060'),theme.ink('#dcece8','#e5e5e5')))
            footer.pack_start(button,False,False,0)
        self.return_btn.set_no_show_all(True)
        self.outline = Gtk.Button.new_with_label('Outline')
        self.outline.set_no_show_all(True)
        self.outline.set_can_focus(False)
        self.outline.set_tooltip_text('Collapse headings and parent lists or expand everything (O)')
        style(self.outline, 'button {background:%s; color:%s; border:0; font-weight:bold;}'
              'button:hover {background:%s;}' % (theme.ink('#dcece8','#e5e5e5'),
              theme.ink('#07585c'),theme.ink('#c9e6df','#d4d4d4')))
        self.outline.connect('clicked', self._outline)
        footer.pack_start(self.outline, False, False, 0)
        self.stage = label('', 'font: bold 14px Sans; color: %s;' % theme.ink('#076f73'))
        footer.pack_end(self.stage, False, False, 8)
        for icon, tooltip, fn in (
                ('go-previous-symbolic', 'Previous step (Left)', lambda: self.go('prev')),
                ('go-next-symbolic', 'Next step (Space)', lambda: self.go('next')),
                ('view-restore-symbolic', 'Toggle full screen (F11)', self.toggle_size),
                ('window-close-symbolic', 'End presentation (Escape)', self.destroy)):
            btn = Gtk.Button.new_from_icon_name(icon, Gtk.IconSize.LARGE_TOOLBAR)
            btn.set_tooltip_text(tooltip)
            btn.set_relief(Gtk.ReliefStyle.NONE)
            btn.set_can_focus(False)
            style(btn, 'button {color:%s; border:0; background:none;} button:hover {background:%s;}' %
                  (theme.ink('#315369'),theme.ink('#dcece8','#e5e5e5')))
            btn.connect('clicked', lambda b, f=fn: f())
            footer.pack_start(btn, False, False, 0)
        page.pack_end(footer, False, False, 0)
        self._manager_signal = PluginManager.connect('extensions-changed', self._extensions)

    @property
    def hover(self):
        return self.primary.hover

    @property
    def folds(self):
        return self.primary.folds

    def start(self):
        self.stack.set_visible_child_name('slide')
        self.show_all()
        self.stack.set_visible_child_name('slide')
        self._fold_provider()
        self._connect_hover()
        self.fullscreen()
        self.present()
        self.render()
        self.panels.focus()

    def _contents(self,*args):
        if self.dark or self.closed:
            return
        self._dismiss()
        dlg = Contents(self)
        target = None
        try:
            dlg.show_all()
            dlg.query.grab_focus()
            if dlg.run() == Gtk.ResponseType.OK:
                target = dlg.selected()
        finally:
            dlg.destroy()
        if not self.closed:
            if target is not None and self.position.jump(target):
                self.render()
            self.panels.focus()

    def _return(self,*args):
        if not self.dark and not self.closed and self.position.back():
            self.render()

    def _branches(self):
        return [s.folds for s in self.panels.slots if s.active and s.folds
                and s.folds.model and s.folds.model.items]

    def _update_outline(self):
        branches = self._branches()
        self.outline.set_visible(bool(branches))
        expand = any(f.model.marks or f.model.zoom.root for f in branches)
        label = 'Expand all' if expand else 'Outline'
        if self.outline.get_label()!=label:
            self.outline.set_label(label)

    def _outline(self, *args):
        if not self.dark:
            self._dismiss()
            branches = self._branches()
            expand = any(f.model.marks or f.model.zoom.root for f in branches)
            for f in branches:
                f.toggle_outline(expand)
            self._update_outline()

    def _fold_provider(self):
        provider = PluginManager.get('zimfold')
        if self.folds and self.folds.provider is provider:
            return
        self._stop_folds()
        if provider and hasattr(provider, 'attach_popup'):
            try:
                from .folding import SlideFolds
                for slot in self.panels.slots:
                    slot.folds = SlideFolds(provider, slot.surface, self._update_outline, self.theme.collapsed)
                    if slot.active:
                        slot.folds.restore(self.position.index, self.position.step)
            except Exception:
                self._stop_folds()
                log.exception('Could not attach the ZimFold presentation controls')

    def _stop_folds(self):
        for slot in self.panels.slots:
            if slot.folds:
                slot.folds.destroy()
                slot.folds = None
        self.outline.hide()

    def _extensions(self, *args):
        if self.closed:
            return
        self._fold_provider()
        if self.hover and PluginManager.get('hoveredit') is not self.hover.plugin:
            self._stop_hover()
            self.hint.set_text('HoverEdit disabled   ·   Esc to finish')

    def _connect_hover(self):
        plugin = PluginManager.get('hoveredit')
        if plugin:
            try:
                from .hover import TeachingSession
                for slot in self.panels.slots:
                    slot.hover = TeachingSession(plugin, slot.surface, self)
                    plugin.register(slot.hover)
                settings = self.hover.settings()
                state = 'Ctrl + hover' if settings.require_ctrl else 'Hover'
                self.hint.set_text((state + ' over a link to explore' if settings.enable_previews else 'Previews disabled')
                                   + '    ·    T for slides    ·    H to hide controls')
                return
            except Exception:
                self._stop_hover()
                log.exception('Could not attach HoverEdit')
        self.hint.set_text('Enable HoverEdit 0.9.5 for link previews    ·    Esc to close')

    def _stop_hover(self):
        for slot in self.panels.slots:
            if slot.hover:
                slot.hover.shutdown()
                slot.hover = None

    def _dismiss(self):
        for slot in self.panels.slots:
            slot.dismiss()

    def open_page(self, path, **kwargs):
        # The explicit open-source arrow exits presentation before navigation.
        nav = self.navigation
        self.destroy()
        return nav.open_page(path, **kwargs)

    def open_notebook(self, *args, **kwargs):
        nav = self.navigation
        self.destroy()
        return nav.open_notebook(*args, **kwargs)

    def _destroyed(self, *args):
        if self.closed:
            return
        self.closed = True
        if self.resize_timer:
            GLib.source_remove(self.resize_timer)
            self.resize_timer = None
        Gtk.StyleContext.remove_provider_for_screen(self.popup_screen, self.popup_style)
        PluginManager.disconnect(self._manager_signal)
        self._stop_folds()
        self._stop_hover()

    def toggle_size(self):
        self.is_full = not self.is_full
        (self.fullscreen if self.is_full else self.unfullscreen)()

    def _resize(self, win, allocation):
        size = allocation.width, allocation.height
        if self.closed or self.dimensions == size or size[0] < 100:
            return
        if self.resize_timer:
            GLib.source_remove(self.resize_timer)
        self.resize_timer = GLib.timeout_add(125, self._relayout)

    def _relayout(self):
        self.resize_timer = None
        if not self.closed and self.dimensions != self.get_size():
            self.render()
        return False

    def render(self, keep=False):
        self._dismiss()
        width, height = self.get_size()
        self.dimensions = width, height
        margin = max(24, int(width * .066))
        self.frame.set_margin_start(margin)
        self.frame.set_margin_end(margin)
        self.frame.set_margin_top(max(14, int(height * .045)))
        self.frame.set_margin_bottom(max(10, int(height * .025)))
        px = max(15, round(min(width/43, height/25, 50)*self.zoom))
        theme = self.theme
        fonts = theme.fonts
        factor = min(width/960, height/540)*self.zoom
        self.popup_style.load_from_data(('#zimslides-stage .zim-hoveredit textview, '
            '#zimslides-stage .zim-hoveredit textview text {font-size: %dpx; font-family: %s; background: #ffffff; color: %s;}' %
            (max(17, int(px*.73)),css_font(fonts.body.family),theme.ink('#172f40'))).encode())
        p = self.position
        slide = p.slide
        bookend = slide.kind != 'slide'
        self.return_btn.set_visible(bool(p.history))
        self.progress.set_visible(not bookend)
        self.accent.set_visible(bookend)
        self.columns.set_homogeneous(bool(slide.picture))
        self.columns.set_spacing(int(px*1.4) if slide.picture else 0)
        self.picture.set_margin_top(px)
        self.picture.set_margin_bottom(px)
        self.picture.display(self.surface.notebook,self.surface.page,slide.picture)
        body = any(part is not None for part in slide.parts[:p.step+1])
        self.copy.set_valign(Gtk.Align.CENTER if bookend and not body else Gtk.Align.FILL)
        self.accent.set_margin_top(max(14,int(height*.12)) if bookend and body else 0)
        column = (width-2*margin-self.columns.get_spacing())//(2 if slide.picture else 1)
        title_size = (2.12 if slide.picture else 2.45) if bookend else 1.55
        self.title.display(slide.title, fonts.heading.pixels(factor,px*title_size), theme.heading, column,
                           True, lines=3, small_caps=theme.small_caps, family=fonts.heading.family,
                           above=int(.72*px),below=int(.38*px if slide.subtitle else .72*px))
        self.subtitle.display(slide.subtitle, fonts.subtitle.pixels(factor,px*(1.12 if bookend else .91)),
                              theme.subtitle, column, below=int(.7*px),family=fonts.subtitle.family)
        self.author.display(slide.author, round(px*.8), theme.ink('#40596c'),column,above=int(.42*px),below=int(.7*px),family=fonts.body.family)
        note = slide.footnote(p.step)
        note_args = dict(size=max(14,round(px*.61)), color=theme.ink('#40596c'),
                         width=width-2*margin,above=8,below=3,lines=3,family=fonts.body.family)
        # An empty label sized like the final note keeps the pictures in
        # place. No later answer is put on screen or in an accessible label.
        upcoming = slide.rows and any(stage > p.step for stage,_ in slide.notes)
        self.note_space.display(slide.footnote(len(slide.parts)-1) if upcoming else '',
                                reserve=True, **note_args)
        self.footnote.display(note, **note_args)
        if note:
            self.note_area.set_visible_child(self.footnote)
        self.footnote.set_tooltip_text(note or None)
        self.count.set_text('%02d / %02d' % (p.index+1, len(p.slides)))
        self.progress.set_fraction((p.index+1)/len(p.slides))
        n = len(p.slide.parts)
        self.stage.set_text(('STEP  %d / %d' % (p.step+1,n)) if n > 1 else '')
        self.panels.display(p,column,px,keep,factor)
        self._update_outline()
        self.panels.focus()

    def go(self, action):
        was = self.position.index
        if self.position.move(action):
            self.render(keep=self.position.index == was)
        else:
            self._dismiss()

    def _key(self, win, event):
        k = event.keyval
        if event.state & (Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.MOD1_MASK):
            return False
        if self.dark:
            if k in (Gdk.KEY_b, Gdk.KEY_B, Gdk.KEY_Escape):
                self.dark = False
                self.stack.set_visible_child_name('slide')
                self.panels.focus()
            return True
        if k == Gdk.KEY_Escape:
            visible = next((s.hover for s in self.panels.slots if s.hover and s.hover.is_visible()),None)
            if visible:
                node = visible if event.state & Gdk.ModifierType.SHIFT_MASK else visible.deepest()
                node.controller.request_close()
            else:
                self.destroy()
        elif k in (Gdk.KEY_b, Gdk.KEY_B):
            self._dismiss()
            self.dark = True
            self.stack.set_visible_child_name('black')
        elif k in (Gdk.KEY_h, Gdk.KEY_H):
            self.controls.set_visible(not self.controls.get_visible())
            self.panels.focus()
        elif k in (Gdk.KEY_t, Gdk.KEY_T):
            self._contents()
        elif k in (Gdk.KEY_r, Gdk.KEY_R):
            self._return()
        elif k in (Gdk.KEY_o, Gdk.KEY_O):
            self._outline()
        elif k == Gdk.KEY_F11:
            self.toggle_size()
        elif k in (Gdk.KEY_Right, Gdk.KEY_Page_Down, Gdk.KEY_space, Gdk.KEY_Return, Gdk.KEY_KP_Enter):
            self.go('prev' if k == Gdk.KEY_space and event.state & Gdk.ModifierType.SHIFT_MASK else 'next')
        elif k in (Gdk.KEY_Left, Gdk.KEY_Page_Up, Gdk.KEY_BackSpace):
            self.go('prev')
        elif k in (Gdk.KEY_Home, Gdk.KEY_End):
            self.go('first' if k == Gdk.KEY_Home else 'last')
        elif k in (Gdk.KEY_plus, Gdk.KEY_equal, Gdk.KEY_KP_Add, Gdk.KEY_minus, Gdk.KEY_KP_Subtract, Gdk.KEY_0):
            delta = -.1 if k in (Gdk.KEY_minus, Gdk.KEY_KP_Subtract) else .1
            self.zoom = 1 if k == Gdk.KEY_0 else min(1.6, max(.6, self.zoom+delta))
            self.render()
        else:
            return False
        return True
