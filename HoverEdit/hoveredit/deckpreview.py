# SPDX-License-Identifier: GPL-2.0-or-later
"""Trusted PowerPoint files. Convert a private copy once, then use Poppler."""
import os
import subprocess
import tempfile
import shutil
import posixpath
import xml.etree.ElementTree as ET
from .filedata import Unavailable, Result, MAX_PDF, _exe, pdf

LIMIT = 128*1024*1024


def office():
    if os.name == 'nt':
        for key in ('ProgramW6432','ProgramFiles','ProgramFiles(x86)','LOCALAPPDATA'):
            base = os.environ.get(key)
            if not base:
                continue
            if key=='LOCALAPPDATA':
                base = os.path.join(base,'Programs')
            for leaf in ('soffice.com','soffice.exe'):
                loc = os.path.join(base,'LibreOffice','program',leaf)
                if os.path.isfile(loc):
                    return loc
    elif os.path.isfile('/Applications/LibreOffice.app/Contents/MacOS/soffice'):
        return '/Applications/LibreOffice.app/Contents/MacOS/soffice'
    return _exe('soffice') or _exe('libreoffice')


class _Scan:
    """Streaming XML target. Keep slide order, slide paths and bounded text only."""
    def __init__(self, mode, paths):
        self.mode = mode
        self.paths = paths
        self.stack = []
        self.order = []
        self.reason = ''
        self.hidden = False
        self.lines = []
        self.length = 0
        self.paragraph = None

    def doctype(self, *args):
        raise Unavailable('Unsupported document type declaration in this deck.')

    def start(self, tag, attrib):
        local = tag.rsplit('}',1)[-1]
        if len(self.stack) >= 512:
            raise Unavailable('Unusually deep XML nesting in this deck.')
        if not self.stack:
            if self.mode == 'main' and local != 'presentation':
                raise Unavailable('Not a PowerPoint presentation.')
            if self.mode == 'slide':
                if local != 'sld':
                    raise Unavailable('Invalid PowerPoint slide.')
                self.hidden = attrib.get('show','1').lower() in ('0','false','off')
        if self.mode == 'main' and local == 'sldId' and self.stack == ['presentation','sldIdLst']:
            if len(self.order) >= 1000:
                raise Unavailable('This presentation has more than 1000 slides.')
            self.order.append(next((v for k,v in attrib.items() if k.endswith('}id')),None))
        elif self.mode in ('index','rels') and local == 'Relationship':
            rtype = attrib.get('Type','').rsplit('/',1)[-1]
            if attrib.get('TargetMode','').lower() == 'external':
                if rtype != 'hyperlink':
                    self.reason = 'External media'
            elif self.mode == 'index' and rtype == 'slide':
                key = attrib.get('Id')
                if not key or key in self.paths or len(self.paths) >= 8000:
                    raise Unavailable('Invalid PowerPoint slide index.')
                self.paths[key] = posixpath.normpath(posixpath.join('ppt',attrib.get('Target',''))).lstrip('/')
        elif self.mode == 'slide' and not self.hidden and local == 'p' and self.length < 24000:
            self.paragraph = []
        self.stack.append(local)

    def data(self, text):
        if self.paragraph is not None and self.stack and self.stack[-1]=='t' and self.length<24000:
            piece = text[:24000-self.length]
            self.paragraph.append(piece)
            self.length += len(piece)

    def end(self, tag):
        if self.stack.pop() == 'p' and self.paragraph is not None:
            value = ''.join(self.paragraph).strip()
            if value:
                self.lines.append(value)
                self.length += 1
            self.paragraph = None

    def close(self):
        return self


def scan_xml(z, name, mode, paths):
    reader = ET.XMLParser(target=_Scan(mode,paths))
    with z.open(name) as part:
        while True:
            chunk = part.read(64 * 1024)
            if not chunk:
                break
            if b'\x00' in chunk:
                raise Unavailable('Unsupported XML encoding in this deck.')
            reader.feed(chunk)
    return reader.close()


def examine(path):
    try:
        import zipfile
    except ImportError:
        raise Unavailable('This Zim build lacks zipfile. Export the slides to PDF and link the PDF.')
    reason = ''
    try:
        with zipfile.ZipFile(path) as z:
            infos = z.infolist()
            if len(infos)>8000 or sum(i.file_size for i in infos)>320*1024*1024:
                raise Unavailable('Expanded PPTX exceeds 320 MiB or 8000 entries. Try a PDF export.')
            if len({i.filename.casefold() for i in infos})!=len(infos):
                raise Unavailable('Ambiguous PowerPoint package.')
            paths = {}
            order = scan_xml(z,'ppt/presentation.xml','main',paths).order
            for entry in infos:
                name = entry.filename
                if name.lower().endswith('vbaproject.bin') or name.lower().startswith(('ppt/embeddings/','ppt/activex/')):
                    reason = 'Embedded objects'
                if name.endswith('.rels'):
                    mode = 'index' if name=='ppt/_rels/presentation.xml.rels' else 'rels'
                    reason = scan_xml(z,name,mode,paths).reason or reason
            slides, seen = [], set()
            for ref in order:
                name = paths[ref]
                if not name.startswith('ppt/slides/') or name in seen:
                    raise Unavailable('Invalid or repeated slide reference.')
                seen.add(name)
                slide = scan_xml(z,name,'slide',paths)
                if slide.hidden:
                    reason = 'Hidden slides'
                    slides.append('Hidden slide\nOpen the original deck to view this slide.')
                else:
                    slides.append(('\n'.join(slide.lines) or 'No slide text\nOpen the original to view the graphics.')[:24000])
            if not slides:
                raise Unavailable('No slides found.')
            return slides,reason
    except Unavailable:
        raise
    except Exception as e:
        raise Unavailable('Cannot read this PPTX. It may be encrypted, damaged or unsupported.') from e


class Deck:
    def __init__(self,path,stamp):
        self.stamp = stamp
        self.temp = None
        self.output = None
        self.size = 0
        self.text,self.note = examine(path)
        if self.note:
            return
        tool = office()
        if not tool or not (_exe('pdfinfo') and _exe('pdftoppm')):
            self.note = 'Install LibreOffice' if not tool else 'Install Poppler'
            return
        try:
            from pathlib import Path
            self.temp = tempfile.TemporaryDirectory(prefix='hoveredit-pptx-')
            tmp = Path(self.temp.name)
            source = tmp/'source.pptx'
            shutil.copyfile(path,source)
            if source.stat().st_size != stamp[1] or os.stat(path).st_mtime_ns!=stamp[0]:
                raise Unavailable('File changed during preparation. Reload to try again.')
            profile = tmp/'profile'
            user = profile/'user'
            user.mkdir(parents=True)
            (user/'registrymodifications.xcu').write_text(
                '<oor:items xmlns:oor="http://openoffice.org/2001/registry">'
                '<item oor:path="/org.openoffice.Office.Common/Security/Scripting">'
                '<prop oor:name="MacroSecurityLevel" oor:op="fuse"><value>3</value></prop>'
                '</item></oor:items>',encoding='utf-8')
            env = os.environ.copy()
            if 'LD_LIBRARY_PATH_ORIG' in env:
                env['LD_LIBRARY_PATH'] = env['LD_LIBRARY_PATH_ORIG']
            subprocess.run([tool,'-env:UserInstallation='+profile.as_uri(),'--headless',
                '--nologo','--nodefault','--norestore','--convert-to','pdf:impress_pdf_Export',
                '--outdir',str(tmp),str(source)],cwd=str(tmp),env=env,timeout=45,check=True,
                stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            out = tmp/'source.pdf'
            size = out.stat().st_size
            if not 0<size<=MAX_PDF:
                self.note = 'Converted deck exceeds limit'
                return
            self.output = str(out)
            self.size = size
        except subprocess.TimeoutExpired:
            self.note = 'Conversion timed out'
        except (OSError,subprocess.CalledProcessError,ImportError):
            self.note = 'LibreOffice conversion failed'
        finally:
            if self.temp:
                for name in ('source.pptx','profile'):
                    item = os.path.join(self.temp.name,name)
                    if os.path.isdir(item):
                        shutil.rmtree(item,ignore_errors=True)
                    else:
                        try:
                            os.unlink(item)
                        except OSError:
                            pass
                if not self.output:
                    self.close()

    def close(self):
        if self.temp:
            try:
                self.temp.cleanup()
            except OSError:
                pass
            self.temp = None


def slide(path,st,page,decks):
    if st.st_size>LIMIT:
        raise Unavailable('The presentation is larger than 128 MiB.')
    stamp = (st.st_mtime_ns,st.st_size)
    deck = decks.get(path)
    if not deck or deck.stamp!=stamp:
        if deck:
            decks.pop(path).close()
        deck = decks[path] = Deck(path,stamp)
        while len(decks)>6 or sum(d.size for d in decks.values())>LIMIT:
            decks.popitem(last=False)[1].close()
    decks.move_to_end(path)
    total = len(deck.text)
    if page>total:
        raise Unavailable('Slide %d does not exist. This deck has %d slides.'%(page,total))
    if deck.output and not deck.note:
        try:
            pix,actual,count = pdf(deck.output,page)
            if count==total and actual==page:
                return Result(path,'pdf',pix,'PowerPoint · Static slide',page,total)
            deck.note = 'Slide count changed'
        except Exception:
            deck.note = 'PDF preview failed'
    return Result(path,'slides',deck.text[page-1],'Text only · '+deck.note,page,total)
