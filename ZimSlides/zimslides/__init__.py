# SPDX-License-Identifier: GPL-2.0-or-later
"""Present a page in Zim Desktop Wiki."""
import logging
from gi.repository import Gtk
from zim.actions import action
from zim.plugins import PluginClass
from zim.gui.pageview import PageViewExtension
from .deck import DeckError, snapshot
from .theme import GREY, resolve
from .typography import FAMILIES

__version__ = '0.4.2'
log = logging.getLogger('zim.plugins.zimslides')


class ZimSlidesPlugin(PluginClass):
    plugin_preferences = (
        ('scheme', 'choice', 'Slide colour scheme', 'Grey', ('Grey','Classic','Custom')),
        ('outline_start', 'choice', 'Start outlines', 'Expanded', ('Expanded','Collapsed')),
        ('heading_font', 'choice', 'Heading font', 'Sans', FAMILIES),
        ('heading_size', 'int', 'Heading size (pt, 0 = auto)', 0, (0, 96)),
        ('subtitle_font', 'choice', 'Subtitle font', 'Sans', FAMILIES),
        ('subtitle_size', 'int', 'Subtitle size (pt, 0 = auto)', 0, (0, 96)),
        ('body_font', 'choice', 'Body font', 'Sans', FAMILIES),
        ('body_size', 'int', 'Body size (pt, 0 = auto)', 0, (0, 96)),
        ('heading_color', 'color', 'Custom heading colour', GREY.heading),
        ('subtitle_color', 'color', 'Custom subtitle colour', GREY.subtitle),
        ('text_color', 'color', 'Custom text colour', GREY.text),
        ('small_caps', 'bool', 'Use small caps for Custom headings', True),
    )

    plugin_info = {
        'name': 'ZimSlides',
        'description': 'Present a Zim page with Shift+F5. Use T to choose a slide and R to return. '
                       'Enable ZimFold for outlines (O) and HoverEdit for link previews. Version ' + __version__,
        'author': 'ZimSlides contributors',
    }


class SlidesExtension(PageViewExtension):
    def __init__(self, plugin, pageview):
        PageViewExtension.__init__(self, plugin, pageview)
        self.showing = None

    @action('Present Slides', accelerator='<Shift>F5', menuhints='view')
    def present_slides(self):
        if self.showing:
            self.showing.present()
            return
        from .presenter import Presenter
        pv = self.pageview
        buf = pv.textview.get_buffer()
        try:
            slides = snapshot(buf)
            theme = resolve(self.plugin.preferences, slides[0].scheme, slides[0].options)
            self.showing = Presenter(pv, self.navigation, slides, buf.get_insert_iter().get_line(), theme)
            self.showing.connect('destroy', self._closed)
            self.showing.start()
        except Exception as exc:
            if self.showing:
                self.showing.destroy()
            if not isinstance(exc, DeckError):
                log.exception('Could not present page')
            dialog = Gtk.MessageDialog(transient_for=pv.get_toplevel(), modal=True,
                message_type=Gtk.MessageType.INFO, buttons=Gtk.ButtonsType.CLOSE, text='Cannot start the presentation')
            dialog.format_secondary_text(str(exc))
            dialog.run()
            dialog.destroy()

    @action('Slide', menuhints='insert')
    def insert_slide(self):
        self._template('BEGIN SLIDE: ', 'Slide title', '')

    @action('Figure Slide…', menuhints='insert')
    def insert_figure_slide(self):
        from .layout import FigureChooser
        pv = self.pageview
        tv = pv.textview
        if not tv.get_editable() or pv.readonly:
            return
        buffer = tv.get_buffer()
        dialog = FigureChooser(pv.get_toplevel())
        try:
            dialog.show_all()
            choice = dialog.run()
            if 1 <= choice <= len(dialog.choices) and tv.get_buffer() is buffer:
                shape = dialog.choices[choice-1][1]
                extra = '\nROW\n'.join('\nCOLUMN\n' if count == 2 else '' for count in shape)
                self._template('BEGIN SLIDE: ', 'Slide title', extra)
        finally:
            dialog.destroy()

    @action('Title Slide', menuhints='insert')
    def insert_title_slide(self):
        self._template('BEGIN TITLE SLIDE: ', 'Presentation title',
                       'SUBTITLE: Subtitle\nAUTHOR: Your name\n')

    @action('Closing Slide', menuhints='insert')
    def insert_closing_slide(self):
        self._template('BEGIN CLOSING SLIDE: ', 'Thank you', 'SUBTITLE: Questions?\n')

    def _template(self, prefix, title, extra):
        pv = self.pageview
        tv = pv.textview
        if not tv.get_editable() or pv.readonly or pv.notebook.readonly or pv.page.readonly:
            return
        b = tv.get_buffer()
        it = b.get_insert_iter()
        if b.get_has_selection() or any(getattr(t,'zim_tag',None) == 'pre' for t in it.get_tags()):
            tv.error_bell()
            return
        if not it.ends_line():
            it.forward_to_line_end()
        with b.user_action:
            b.place_cursor(it)
            if not it.starts_line():
                b.insert_at_cursor('\n')
            b.set_editmode([])
            b.insert_at_cursor(prefix)
            start = b.get_insert_iter().get_offset()
            b.insert_at_cursor(title+'\n'+extra+'\nEND SLIDE\n')
            b.select_range(b.get_iter_at_offset(start + len(title)), b.get_iter_at_offset(start))
        pv.scroll_cursor_on_screen()

    def _closed(self, *args):
        self.showing = None

    def teardown(self):
        if self.showing:
            self.showing.destroy()
