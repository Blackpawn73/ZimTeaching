# SPDX-License-Identifier: GPL-2.0-or-later
"""Review and preflight a snapshot of the current Zim page, without writing it."""
import weakref
from gi.repository import Gtk,GLib,Pango
from .resolver import attachment_link,web_link,is_page_link,resolve_target,KIND_PAGE
from .filedata import shared,file_location,WORKER,PDF_WORKER,Unavailable
from . import webdata


def links(host):
    tree=host.textview.get_buffer().get_parsetree()
    if not tree:
        return []
    unique={}
    for token in tree.iter_elements('link'):
        href=token.attrib.get('href')
        if href:
            unique.setdefault(href.strip(),None)
    return list(unique)


def finish(ref,job):
    dialog=ref()
    if dialog and not dialog.closed and dialog.job is job:
        dialog.done(job)
    return False


def _check_tools():
    try:
        from .deckpreview import office
        from .filedata import _exe
        programs = [('LibreOffice',office()),('pdfinfo',_exe('pdfinfo')),('pdftoppm',_exe('pdftoppm'))]
        try:
            import zipfile
        except ImportError:
            programs.append(('Python zipfile',None))
        return '  ·  '.join(name+(' found' if val else ' missing') for name,val in programs)
    except Exception as e:
        return 'PowerPoint support unavailable: '+str(e)


def _tools_ready(ref,job):
    dialog=ref()
    if dialog and not dialog.closed and not job.cancelled():
        dialog.tools_label.set_text(job.result())
    return False


def show_prepare(session):
    existing=getattr(session,'_prepare_dialog',None)
    if existing is not None:
        existing.present()
        return existing
    if not session.host.page or not session.controller.request_close():
        return
    dialog=Prepare(session)
    session._prepare_dialog=dialog
    dialog.show_all()
    dialog.present()
    return dialog


class Prepare(Gtk.Dialog):
    def __init__(self,session):
        super().__init__(title='Prepare presentation',transient_for=session.window,
                         modal=True,destroy_with_parent=True)
        self.set_default_size(710,465)
        self.session=session
        self.page=session.host.page
        self.closed=False
        self.job=None
        self.rows=[]
        self.queue=[]
        self.cache=shared(session)
        self.grants=session.plugin._download_grants.setdefault(session.notebook,set())
        self.trust=session.plugin._trusted_decks.setdefault(session.notebook,set())
        self.root=session.notebook.folder.path
        folder=session.notebook.get_attachments_dir(self.page)
        self.folder=folder.path if folder else None
        box=self.get_content_area()
        box.set_border_width(14)
        box.set_spacing(10)
        def label(value):
            lab=Gtk.Label(label=value,xalign=0)
            lab.set_line_wrap(True)
            lab.set_max_width_chars(78)
            box.pack_start(lab,False,False,0)
            return lab
        from . import __version__
        label('HoverEdit '+__version__+'  ·  '+self.page.name)
        self.tools_label=label('Checking LibreOffice and Poppler…')
        ref=weakref.ref(self)
        WORKER.submit(_check_tools).add_done_callback(lambda job:GLib.idle_add(_tools_ready,ref,job))
        settings=session.settings()
        if not settings.enable_previews or not settings.attachment_previews:
            label('File hovers are disabled. Enable hover previews and local file attachments in HoverEdit preferences.')
        elif settings.require_ctrl:
            label('Hold Ctrl while hovering. This is enabled in HoverEdit preferences.')
        label('Select links to prepare before presenting. Select only trusted decks and files. '
              'Selecting a web link contacts that site for text and up to three images. Wikipedia previews may also contact Wikimedia. '
              'Keep Zim open to reuse prepared previews.')
        self.scroll=Gtk.ScrolledWindow()
        self.scroll.set_policy(Gtk.PolicyType.NEVER,Gtk.PolicyType.AUTOMATIC)
        box.pack_start(self.scroll,True,True,0)
        self.listbox=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=4)
        self.scroll.add(self.listbox)
        self.progress=Gtk.ProgressBar()
        box.pack_start(self.progress,False,False,0)
        self.note=label('')
        self.close_btn=self.add_button('Close',Gtk.ResponseType.CLOSE)
        self.go=self.add_button('Prepare selected',Gtk.ResponseType.APPLY)
        self.connect('response',self.respond)
        self.connect('destroy',self.stop)
        settings=session.settings()
        for href in links(session.host):
            local=attachment_link(href)
            url=web_link(href)
            if local and settings.attachment_previews:
                kind=local[1].upper()
                trusted=local[0].startswith('~/Downloads/') or local[1]=='pptx'
                self.add_row(href,kind,local,not trusted,'Approval required' if trusted else 'Local file')
            elif url and settings.web_cards:
                self.add_row(url,'WEB',None,False,'Cached' if url in self.cache['web'] else 'Opt in to fetch')
            elif '.pptx' in href.lower() and not local and not url:
                self.add_row(href,'SKIP',None,False,'Use a local file link or ./name.pptx')
            elif is_page_link(href):
                self.add_row(href,'PAGE',None,True,'Check page')
            else:
                self.add_row(href,'SKIP',None,False,'Unsupported or disabled')
        if not self.rows:
            label('No links found on this page.')
        self.update_count()

    def add_row(self,href,kind,local,selected,status):
        row=Gtk.Box(spacing=8)
        check=Gtk.CheckButton()
        check.set_active(selected)
        check.set_sensitive(kind!='SKIP')
        check.connect('toggled',lambda *_: self.update_count())
        row.pack_start(check,False,False,0)
        tag=Gtk.Label(label=kind,xalign=0)
        tag.set_width_chars(6)
        row.pack_start(tag,False,False,0)
        title=Gtk.Label(label=href,xalign=0)
        title.set_ellipsize(Pango.EllipsizeMode.MIDDLE)
        title.set_tooltip_text(href)
        row.pack_start(title,True,True,0)
        result=Gtk.Label(label=status,xalign=1)
        result.set_max_width_chars(27)
        result.set_ellipsize(Pango.EllipsizeMode.END)
        row.pack_end(result,False,False,0)
        self.listbox.pack_start(row,False,False,0)
        self.rows.append((href,kind,local,check,result))

    def update_count(self):
        n=sum(check.get_active() for _,_,_,check,_ in self.rows)
        self.go.set_sensitive(n>0)
        self.note.set_text('%d of %d links selected. Web links, PowerPoint and Downloads start unchecked.'%(n,len(self.rows)))

    def respond(self,dlg,response):
        if response!=Gtk.ResponseType.APPLY:
            self.destroy()
            return
        if self.job or self.closed:
            return
        for row in self.rows:
            if row[1]!='SKIP':
                row[-1].set_text('Queued' if row[3].get_active() else 'Skipped')
                row[-1].set_tooltip_text(None)
        self.progress.set_fraction(0)
        self.queue=[row for row in self.rows if row[3].get_active()]
        self.total=len(self.queue)
        self.errors=self.partial=self.count=0
        self.listbox.set_sensitive(False)
        self.go.set_sensitive(False)
        self.close_btn.set_label('Stop and close')
        self.advance()

    def advance(self):
        if self.closed:
            return False
        if not self.queue:
            self.go.set_sensitive(True)
            self.listbox.set_sensitive(True)
            self.close_btn.set_label('Close')
            issues='1 issue' if self.errors==1 else '%d issues'%self.errors
            self.note.set_text('%d ready · %d text only · %s. Hover over a result for details.'%
                               (self.count-self.errors-self.partial, self.partial, issues))
            return False
        self.current=self.queue.pop(0)
        href,kind,local,_,label=self.current
        label.set_text('Preparing…')
        self.note.set_text('Checking %d of %d · %s'%(self.count+1,self.total,kind))
        self.job=None
        if kind=='PAGE':
            target=resolve_target(self.session.notebook,self.page,href)
            self.record('Page exists' if target.kind==KIND_PAGE else 'Page missing or empty',target.kind!=KIND_PAGE)
            return False
        if kind=='WEB':
            self.job=webdata.WEB_WORKER.submit(webdata.fetch,href)
        else:
            root,folder,link=file_location(self.root,self.folder,local)
            if local[0].startswith('~/Downloads/') and kind!='PPTX':
                self.grants.add(link[0])
            if kind=='PPTX':
                self.trust.add((folder,link[0]))
            document=kind in ('PDF','PPTX')
            worker=PDF_WORKER if document else WORKER
            self.job=worker.submit(self.cache[document].load,root,folder,link,False,True)
        ref=weakref.ref(self)
        self.job.add_done_callback(lambda job:GLib.idle_add(finish,ref,job))
        return False

    def done(self,job):
        self.job=None
        href,kind,local,_,label=self.current
        try:
            result=job.result()
        except (Unavailable,FileNotFoundError,PermissionError) as e:
            message='File not found' if isinstance(e,FileNotFoundError) else str(e)
            if kind=='WEB' and href in self.cache['web']:
                message+=' (previous card retained)'
            self.record(message,True)
        except Exception:
            self.record('Cannot preview this link',True)
        else:
            if kind=='WEB':
                webdata.remember(self.cache['web'],href,result)
                self.record('Cached · '+result.host)
            elif result.kind=='slides':
                self.partial+=1
                self.record(result.note)
            elif result.kind=='pdf':
                if result.page!=local[2]:
                    self.record('Page outside document',True)
                else:
                    self.record('Ready · %d / %d'%(result.page,result.pages))
            else:
                self.record('Checked · '+result.note)

    def record(self,message,error=False):
        self.count+=1
        self.errors+=int(error)
        label=self.current[-1]
        label.set_text(('! ' if error else '')+message)
        label.set_tooltip_text(message)
        self.progress.set_fraction(self.count/max(1,self.total))
        GLib.idle_add(self.advance)

    def stop(self,*args):
        self.closed=True
        if self.job:
            self.job.cancel()
        self.queue.clear()
        if getattr(self.session,'_prepare_dialog',None) is self:
            self.session._prepare_dialog=None
