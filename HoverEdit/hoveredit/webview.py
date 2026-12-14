# SPDX-License-Identifier: GPL-2.0-or-later
"""An inert web card with an explicit fetch action, never an embedded browser."""
from urllib.parse import urlsplit
import weakref
from gi.repository import Gtk, GLib, Pango, GdkPixbuf
from . import webdata, webarticle
from .filedata import shared, Unavailable


def _progress(ref,card):
    view=ref()
    if view and not view.closed and view.job:
        view.draw(pending=card)
    return False


def _finish(ref,job):
    view=ref()
    if view and not view.closed and view.job is job:
        view.job=None
        try:
            card=job.result()
        except Unavailable as e:
            view.draw(str(e))
        else:
            webdata.remember(view.cache,view.url,card)
            view.draw()
    return False


class WebCard:
    web=True
    def __init__(self,popup,url):
        self.popup,self.url=popup,url
        self.cache=shared(popup.handler)['web']
        self.closed=False
        self.job=None
        popup.show_editor()
        popup.body.hide()
        popup.set_title(urlsplit(url).hostname,'WEB')
        popup.open_button.set_tooltip_text('Open in browser')
        popup.open_button.set_sensitive(True)
        self.scroll=Gtk.ScrolledWindow()
        self.scroll.set_policy(Gtk.PolicyType.AUTOMATIC,Gtk.PolicyType.AUTOMATIC)
        popup.vbox.pack_start(self.scroll,True,True,0)
        self.draw()

    def draw(self,error=None,pending=None):
        old=self.scroll.get_child()
        if old is not None:
            old.destroy()
        box=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=9)
        box.set_border_width(14)
        def label(value,bold=False,muted=False,parent=box):
            lab=Gtk.Label(xalign=0)
            lab.set_line_wrap(True)
            lab.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
            lab.set_max_width_chars(48)
            if bold:
                lab.set_markup('<span size="large" weight="bold">'+GLib.markup_escape_text(value)+'</span>')
            else:
                lab.set_text(value)
            if muted:
                lab.get_style_context().add_class('dim-label')
            parent.pack_start(lab,False,False,0)
            return lab
        card=pending or self.cache.get(self.url)
        title=label(card.title if card else 'Web link',True)
        title.set_tooltip_text(self.url)
        if not card or not webarticle.wikipedia(self.url):
            label(self.url,muted=True)
        if error:
            label(error)
        elif not card:
            label('Fetch the article and up to three images from Wikipedia and Wikimedia?'
                  if webarticle.wikipedia(self.url) else 'Fetch page text and up to three images from this site?')
        row=Gtk.Box(spacing=12)
        self.button=Gtk.Button.new_with_label('Fetching…' if self.job else 'Refresh preview' if card else 'Fetch preview')
        self.button.set_focus_on_click(False)
        self.button.set_sensitive(self.job is None)
        self.button.connect('clicked',self.load)
        row.pack_start(self.button,False,False,0)
        box.pack_start(row,False,False,0)
        if card:
            topics=bool(card.blocks and card.blocks[0][0]=='topic')
            if topics:
                label('%d discussions · Opens in browser'%len(card.blocks),muted=True,parent=row)
            elif pending:
                label('Loading images…',muted=True,parent=row)
            elif card.pictures:
                self.gallery(box,row,card,label)
            elif card.blocks:
                label('Text excerpt' if card.partial else 'Page text',muted=True,parent=row)
            if not card.blocks:
                if card.description:
                    label(card.description)
                label('Summary only. This page may need JavaScript or a sign-in. Use the arrow above to open it in your browser.',muted=True)
            else:
                box.pack_start(Gtk.Separator(),False,False,0)
            for style,value,target in card.blocks:
                if style=='topic':
                    link=Gtk.Button()
                    link.set_relief(Gtk.ReliefStyle.NONE)
                    link.set_focus_on_click(False)
                    link.set_tooltip_text(target)
                    line=Gtk.Box(spacing=12)
                    number=label('#'+target.rsplit('/',1)[1],muted=True,parent=line)
                    number.set_width_chars(6)
                    name=label(value,parent=line)
                    line.set_child_packing(name,True,True,0,Gtk.PackType.START)
                    line.pack_end(Gtk.Label(label='↗'),False,False,0)
                    link.add(line)
                    link.connect('clicked',self._open_topic,target)
                    box.pack_start(link,False,False,0)
                else:
                    label(('•  ' if style=='bullet' else '')+value,style=='heading')
        self.scroll.add(box)
        self.scroll.show_all()
        self.status=('Loading…' if self.job else 'Saved for this session' if card else 'No preview stored')+' · Esc closes'
        if card and card.partial:
            self.status='Large page · Showing the beginning · '+self.status
        self.popup.set_status(self.status)

    def gallery(self,box,row,card,label):
        pictures=card.pictures
        panel=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=6)
        art=Gtk.Image()
        zoom=Gtk.Button()
        zoom.set_relief(Gtk.ReliefStyle.NONE)
        zoom.set_focus_on_click(False)
        zoom.add(art)
        zoom.set_halign(Gtk.Align.CENTER)
        self.zoom=zoom
        panel.pack_start(zoom,False,False,0)
        caption=label('',muted=True,parent=panel)
        caption.set_xalign(.5)
        caption.set_lines(1)
        caption.set_ellipsize(Pango.EllipsizeMode.END)
        box.pack_start(panel,False,False,0)
        controls=Gtk.Box(spacing=5)
        row.pack_end(controls,False,False,0)
        prev=Gtk.Button.new_with_label('‹')
        nxt=Gtk.Button.new_with_label('›')
        toggle=Gtk.Button()
        self.prev,self.next,self.toggle=prev,nxt,toggle
        self.art=art
        index=0
        large=False
        count=Gtk.Label()
        def display(step=0):
            nonlocal index
            index=(index+step)%len(pictures)
            pix,title=pictures[index]
            w,h=pix.get_width(),pix.get_height()
            scale=min(1.,420/w,142/h)
            if not large and scale<1.:
                pix=pix.scale_simple(max(1,round(w*scale)),max(1,round(h*scale)),GdkPixbuf.InterpType.BILINEAR)
            zoom.set_tooltip_text('Click for a smaller image' if large else 'Click to expand the image and caption')
            caption.set_lines(8 if large else 1)
            art.set_from_pixbuf(pix)
            caption.set_text(title)
            caption.set_tooltip_text(title or None)
            caption.set_no_show_all(not title)
            caption.set_visible(bool(title))
            count.set_text('%d / %d'%(index+1,len(pictures)))
            toggle.set_label('Show images' if panel.get_no_show_all() else 'Hide images')
        def expand(button):
            nonlocal large
            large=not large
            display()
        zoom.connect('clicked',expand)
        def switch(button):
            hiding=panel.get_visible()
            panel.set_no_show_all(hiding)
            panel.set_visible(not hiding)
            prev.set_sensitive(not hiding)
            nxt.set_sensitive(not hiding)
            display()
        for button,tip in ((toggle,'Show or hide images'),(prev,'Previous image'),(nxt,'Next image')):
            if button==toggle or len(pictures)>1:
                button.set_focus_on_click(False)
                button.set_tooltip_text(tip)
                if button==nxt:
                    controls.pack_start(count,False,False,0)
                controls.pack_start(button,False,False,0)
        prev.connect('clicked',lambda b:display(-1))
        nxt.connect('clicked',lambda b:display(1))
        toggle.connect('clicked',switch)
        display()

    def _open_topic(self,button,target):
        from zim.gui.applications import open_url
        open_url(self.popup.host,target)

    def load(self,*args):
        if self.job or self.closed:
            return
        ref=weakref.ref(self)
        self.job=webdata.WEB_WORKER.submit(webdata.fetch,self.url,
                lambda card: GLib.idle_add(_progress,ref,card))
        self.job.add_done_callback(lambda future:GLib.idle_add(_finish,ref,future))
        self.draw()

    def open_file(self):
        from zim.gui.applications import open_url
        open_url(self.popup.host,self.url)

    def close(self):
        self.closed=True
        if self.job:
            self.job.cancel()
        self.popup.open_button.set_tooltip_text('Open page in editor')
        self.scroll.destroy()
        self.popup=self.job=None
