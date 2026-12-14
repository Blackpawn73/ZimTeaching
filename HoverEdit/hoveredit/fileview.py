# SPDX-License-Identifier: GPL-2.0-or-later
"""Read-only attachment pane. All widget operations run on the GTK thread."""
import logging
import os
import weakref
from gi.repository import Gtk, GdkPixbuf, GLib, Pango
from . import icons
from .filedata import shared, file_location, WORKER, PDF_WORKER, Unavailable, resolve

log = logging.getLogger('zim.plugins.hoveredit')
STEPS = (0.25, 0.4, 0.5, 0.67, 0.8, 1., 1.25, 1.5, 2., 2.5, 3., 4.)


def _deliver(ref, serial, future):
    view = ref()
    if view and view.serial == serial and not view.closed and not future.cancelled():
        try:
            view.loaded(future)
        except Exception:
            log.exception('Could not display the attachment')
            view.result = None
            view.controls()
            view.message('This preview could not be displayed.')
            view.status_line('Preview unavailable · Esc closes')
    return False


class AttachmentView:
    def __init__(self, popup, root, folder, link):
        self.popup = popup
        self.root, self.folder, self.link = file_location(root,folder,link)
        self.deck = link[1]=='pptx'
        self.deck_key = (self.folder,self.link[0])
        self.trusted = popup.handler.plugin._trusted_decks.setdefault(popup.handler.notebook,set())
        self.external_deck = self.deck and not link[0].startswith(('./','../'))
        self.download = link[0].startswith('~/Downloads/') and not self.deck
        self.grants = None
        if self.download:
            self.grants = popup.handler.plugin._download_grants.setdefault(popup.handler.notebook,set())
        self.page = link[2]
        self.closed = False
        self.serial = 0
        self.job = self.timer = self.result = self.path = None
        self.status = 'Loading attachment…'
        self.zoom = 1.
        self.fit = True
        self.last_size = None
        self.is_pdf = link[1] in ('pdf','pptx')
        self.cache = shared(popup.handler)[self.is_pdf]
        popup.show_editor()
        popup.body.hide()
        popup.set_title(link[0] if self.download or self.external_deck else os.path.basename(link[0]), link[1].upper())
        popup.open_button.set_tooltip_text('Open original with the default application')
        popup.open_button.set_sensitive(False)
        self.panel = Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=2)
        popup.vbox.pack_start(self.panel,True,True,0)
        bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL,spacing=2)
        self.panel.pack_start(bar,False,False,0)
        def button(label,tip,action,end=False):
            b = Gtk.Button.new_with_label(label)
            b.set_tooltip_text(tip)
            b.set_focus_on_click(False)
            b.set_relief(Gtk.ReliefStyle.NONE)
            b.connect('clicked',lambda *_: action())
            (bar.pack_end if end else bar.pack_start)(b,False,False,0)
            return b
        if self.is_pdf:
            self.previous = button('‹','Previous slide' if self.deck else 'Previous PDF page',lambda:self.turn(-1))
            self.counter = Gtk.Label(label='…')
            bar.pack_start(self.counter,False,False,0)
            self.next = button('›','Next slide' if self.deck else 'Next PDF page',lambda:self.turn(1))
        self.minus = button('−','Zoom out',lambda:self.step(-1))
        self.percent = button('Fit','Reset zoom or fit to window',self.reset)
        self.plus = button('+','Zoom in',lambda:self.step(1))
        self.reload = icons.button('refresh')
        self.reload.set_tooltip_text('Reload from disk')
        self.reload.set_focus_on_click(False)
        self.reload.set_relief(Gtk.ReliefStyle.NONE)
        self.reload.connect('clicked',lambda *_:self.request(True))
        bar.pack_end(self.reload,False,False,0)
        self.scroll = Gtk.ScrolledWindow()
        self.scroll.set_policy(Gtk.PolicyType.AUTOMATIC,Gtk.PolicyType.AUTOMATIC)
        self.panel.pack_start(self.scroll,True,True,0)
        self.scroll.connect('size-allocate',self.resized)
        self.panel.show_all()
        self.allow_button = None
        if (self.download and self.link[0] not in self.grants) or (self.deck and self.deck_key not in self.trusted):
            self.controls()
            self.reload.set_sensitive(False)
            self.status_line('PowerPoint · Read-only · Esc closes' if self.deck else 'Outside this notebook · Downloads · Esc closes')
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=10)
            box.set_valign(Gtk.Align.CENTER)
            message = Gtk.Label(label=('Preview this trusted PowerPoint file using local conversion?' if self.deck
                                       else 'This link points into your Downloads folder.'))
            message.set_line_wrap(True)
            message.set_max_width_chars(40)
            message.set_justify(Gtk.Justification.CENTER)
            box.pack_start(message,False,False,0)
            self.allow_button = Gtk.Button.new_with_label('Preview this file')
            self.allow_button.set_tooltip_text('Allow this file for this notebook until Zim closes')
            self.allow_button.set_halign(Gtk.Align.CENTER)
            self.allow_button.set_focus_on_click(False)
            self.allow_button.connect('clicked',self.allow)
            box.pack_start(self.allow_button,False,False,0)
            self.replace(box)
        else:
            self.request()

    def allow(self, button):
        if self.closed or button is not self.allow_button:
            return
        if self.download:
            self.grants.add(self.link[0])
        if self.deck:
            self.trusted.add(self.deck_key)
        self.allow_button = None
        self.reload.set_sensitive(True)
        self.request()

    def status_line(self, text):
        self.status = text
        self.popup.set_status(text)

    def controls(self):
        for b in (self.minus,self.percent,self.plus):
            b.set_sensitive(self.result is not None)
        if self.is_pdf:
            self.previous.set_sensitive(bool(self.result and self.page>1))
            self.next.set_sensitive(bool(self.result and self.page<self.result.pages))
            self.counter.set_text('%d / %d'%(self.page,self.result.pages) if self.result else '…')

    def request(self, refresh=False):
        if self.closed or (self.download and self.link[0] not in self.grants) or (self.deck and self.deck_key not in self.trusted):
            return
        self.serial += 1
        if self.job:
            self.job.cancel()
        self.result = self.path = self.last_size = self.picture = None
        if self.timer:
            GLib.source_remove(self.timer)
            self.timer = None
        self.popup.open_button.set_sensitive(False)
        self.controls()
        self.status_line('Loading attachment…')
        self.message('Preparing slide %d…'%self.page if self.deck else
                     'Loading page %d…'%self.page if self.is_pdf else 'Loading…')
        ref, serial = weakref.ref(self),self.serial
        worker = PDF_WORKER if self.is_pdf else WORKER
        self.job = worker.submit(self.cache.load,self.root,self.folder,(*self.link[:2],self.page),refresh)
        self.job.add_done_callback(lambda future:GLib.idle_add(_deliver,ref,serial,future))

    def replace(self, widget):
        old = self.scroll.get_child()
        if old is not None:
            old.destroy()
        self.scroll.add(widget)
        self.scroll.show_all()
        for adj in (self.scroll.get_hadjustment(),self.scroll.get_vadjustment()):
            adj.set_value(0)

    def message(self, text):
        label = Gtk.Label(label=text)
        label.set_line_wrap(True)
        label.set_max_width_chars(40)
        label.set_justify(Gtk.Justification.CENTER)
        label.set_margin_start(10)
        label.set_margin_end(10)
        self.replace(label)

    def loaded(self, future):
        self.job = None
        try:
            self.result = future.result()
        except Exception as exc:
            if isinstance(exc,Unavailable):
                msg = str(exc)
            elif isinstance(exc,FileNotFoundError):
                msg = ('File not found in Downloads. Check the filename and folder.' if self.download else
                       'Attachment not found. Check the link or reload after restoring the file.')
            elif isinstance(exc,ImportError):
                msg = 'Zim is missing the Python module %s. Try a PDF export.' % (exc.name or 'needed for this file')
            elif isinstance(exc,PermissionError):
                msg = 'No permission to read this attachment.'
            else:
                log.debug('Attachment preview failed',exc_info=True)
                msg = 'The attachment could not be displayed.'
            try:
                self.path = resolve(self.root,self.folder,self.link[0])[0]
            except Exception:
                self.path = None
            self.message(msg)
            self.status_line('Preview unavailable · Esc closes')
        else:
            r = self.result
            self.path, self.page = r.path,r.page
            self.status_line(('Downloads · ' if self.download else '') + r.note+' · Read-only · Esc closes')
            self.popup.status.set_tooltip_text(r.note)
            if r.kind in ('image','pdf'):
                self.picture = Gtk.Image()
                self.replace(self.picture)
                self.paint()
            else:
                self.render_text()
        self.controls()
        self.popup.open_button.set_sensitive(bool(self.path))

    def turn(self, delta):
        if self.result and 1 <= self.page + delta <= self.result.pages:
            self.page += delta
            self.request()

    def step(self, direction):
        if not self.result:
            return
        if direction>0:
            self.zoom = next((v for v in STEPS if v>self.zoom+0.001),STEPS[-1])
        else:
            self.zoom = next((v for v in reversed(STEPS) if v<self.zoom-0.001),min(self.zoom,STEPS[0]))
        self.fit = False
        self.paint()

    def reset(self):
        self.zoom, self.fit = 1.,True
        self.paint()

    def resized(self, widget, allocation):
        size = allocation.width,allocation.height
        if self.closed or not self.result or size==self.last_size or min(size)<10:
            return
        self.last_size = size
        if self.result.kind in ('text','table') or (not self.fit and self.result.kind!='html'):
            return
        if self.timer:
            GLib.source_remove(self.timer)
        self.timer = GLib.timeout_add(95,self.paint_later)

    def paint_later(self):
        self.timer = None
        if not self.closed and self.result:
            self.paint()
        return False

    def paint(self):
        if not self.result or self.closed:
            return
        r = self.result
        if r.kind not in ('image','pdf'):
            self.render_text()
            return
        pix = r.content
        w,h = pix.get_width(),pix.get_height()
        if self.fit:
            width = max(64,self.scroll.get_allocated_width()-24)
            height = max(64,self.scroll.get_allocated_height()-16)
            self.zoom = min(1.,width/w) if self.is_pdf and not self.deck else min(1.,width/w,height/h)
        factor = min(self.zoom,4800/max(w,h),(10000000/(w*h))**0.5)
        if factor!=1.:
            pix = pix.scale_simple(max(1,round(w*factor)),max(1,round(h*factor)),
                                   GdkPixbuf.InterpType.BILINEAR)
        self.zoom = factor
        self.picture.set_from_pixbuf(pix)
        self.percent.set_label('Fit' if self.fit else '%d%%'%round(factor*100))

    def render_text(self):
        r = self.result
        view = Gtk.TextView()
        view.set_editable(False)
        view.set_cursor_visible(False)
        view.set_left_margin(12)
        view.set_right_margin(12)
        view.set_top_margin(8)
        view.set_bottom_margin(8)
        view.set_wrap_mode(Gtk.WrapMode.NONE if r.kind=='table' else Gtk.WrapMode.WORD_CHAR)
        buf = view.get_buffer()
        for name,factor in [('h1',1.45),('h2',1.28),('h3',1.16),('h4',1.10),('b',1.),('strong',1.)]:
            buf.create_tag(name,scale=self.zoom*factor,weight=Pango.Weight.BOLD,
                           pixels_above_lines=5,pixels_below_lines=4)
        for tag in ('p','em','i','pre','code'):
            opts = {'scale':self.zoom}
            if tag in ('pre','code'):
                opts.update(family='monospace',wrap_mode=Gtk.WrapMode.NONE)
            elif tag in ('em','i'):
                opts.update(style=Pango.Style.ITALIC)
            buf.create_tag(tag,**opts)
        blocks = r.content if r.kind=='html' else [('pre' if r.kind=='table' else 'p',r.content)]
        if r.kind=='slides':
            title,_,body = r.content.partition('\n')
            blocks = [('h2', title), ('p',body)]
        for kind,data in blocks:
            if kind=='image':
                factor = self.zoom*min(1.,max(90,self.scroll.get_allocated_width()-52)/data.get_width())
                buf.insert_pixbuf(buf.get_end_iter(),data.scale_simple(max(1,int(data.get_width()*factor)),
                    max(1,int(data.get_height()*factor)),GdkPixbuf.InterpType.BILINEAR))
                buf.insert(buf.get_end_iter(),'\n')
            else:
                buf.insert_with_tags_by_name(buf.get_end_iter(),data+'\n',kind)
        if not blocks:
            buf.set_text('No static content to display.')
        self.percent.set_label('%d%%'%round(self.zoom*100))
        self.replace(view)

    def open_file(self):
        if not self.path or self.closed:
            return
        try:
            path = resolve(self.root,self.folder,self.link[0])[0]
            if path!=self.path:
                raise Unavailable()
            from zim.newfs import LocalFile
            from zim.gui.applications import open_file
            open_file(self.popup.host,LocalFile(path))
        except Exception:
            self.status_line('Cannot open this file. Check the attachment and try again.')

    def close(self):
        self.closed = True
        self.serial += 1
        if self.job:
            self.job.cancel()
        if self.timer:
            GLib.source_remove(self.timer)
        self.popup.open_button.set_sensitive(True)
        self.popup.open_button.set_tooltip_text('Open page in editor')
        self.popup.status.set_tooltip_text(None)
        self.result = self.job = self.picture = None
        self.panel.destroy()
        self.cache = self.popup = None
