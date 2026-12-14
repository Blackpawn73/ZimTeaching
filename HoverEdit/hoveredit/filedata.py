# SPDX-License-Identifier: GPL-2.0-or-later
"""Bounded local readers. No notebook or widget access on the worker."""
import os
import re
import stat
from collections import OrderedDict, namedtuple
from concurrent.futures import ThreadPoolExecutor

from gi.repository import GdkPixbuf
from .media import FORMATS, MAX_FILE, _decode, _local

WORKER = ThreadPoolExecutor(max_workers=1, thread_name_prefix='HoverEdit-files')
PDF_WORKER = ThreadPoolExecutor(max_workers=1, thread_name_prefix='HoverEdit-pdf')
Result = namedtuple('Result', 'path kind content note page pages')
TEXT_LIMIT = 128 * 1024
CACHE_LIMIT = 24 * 1024 * 1024
MAX_PDF = 64 * 1024 * 1024


class Unavailable(Exception):
    pass


def resolve(root, folder, name):
    """Reject alternate streams, devices and aliases pointing outside the notebook."""
    if not root or not folder or not name or len(name) > 4096:
        raise Unavailable('No local attachment folder.')
    name = name.replace('\\', '/')
    if any(ord(c) < 32 for c in name) or ':' in name or name.startswith(('/', '~')):
        raise Unavailable('Only relative paths inside this notebook can be previewed.')
    for part in name.split('/'):
        if part in ('.', '..'):
            continue
        if not part or part.endswith((' ', '.')) or re.fullmatch(
                r'(con|prn|aux|nul|com[0-9¹²³]|lpt[0-9¹²³])', part.split('.')[0].rstrip(), re.I):
            raise Unavailable('Invalid attachment path.')
    path = _local(root, folder, name)
    if not path or os.path.splitext(path)[1].lower() != os.path.splitext(name)[1].lower():
        raise Unavailable('This link leaves the allowed folder or changes the file type.')
    st = os.stat(path)
    if not stat.S_ISREG(st.st_mode):
        raise Unavailable('The link must point to a regular file.')
    return path, st


def image(path, size, limit=2400):
    if not 0 < size <= MAX_FILE:
        raise Unavailable('Image is empty or larger than 12 MiB.')
    fmt = FORMATS[os.path.splitext(path)[1].lower()]
    pix = _decode(path, fmt, limit, limit, full=True)
    if pix is None:
        raise Unavailable('Unsupported or invalid image, or larger than 16 megapixels.')
    return pix


def read_text(path):
    with open(path, 'rb') as f:
        data = f.read(TEXT_LIMIT + 1)
    clipped = len(data) > TEXT_LIMIT
    data = data[:TEXT_LIMIT]
    if data.startswith((b'\xff\xfe', b'\xfe\xff')):
        text = data.decode('utf-16', 'replace')
    else:
        if b'\0' in data:
            raise Unavailable('This file does not look like text.')
        try:
            text = data.decode('utf-8-sig')
        except UnicodeDecodeError:
            text = data.decode('cp1252', 'replace')
    return text.replace('\0', ' ').replace('\r\n', '\n').replace('\r', '\n'), clipped


def csv_rows(text, ext):
    # Small parser for bundled Zim builds without Python's optional _csv extension.
    head = text.partition('\n')[0]
    sep = '\t' if ext == 'tsv' else max(',;\t', key=head.count)
    rows, row, field, quoted = [], [], [], False
    i = 0
    clipped = False
    while i <= len(text):
        c = text[i] if i < len(text) else '\n'
        i += 1
        if c == '"' and (quoted or not field):
            if quoted and text[i:i+1] == '"':
                field.append(c)
                i += 1
            else:
                quoted = not quoted
        elif (not quoted and c in (sep, '\n')) or i > len(text):
            value = ''.join(field).replace('\n', ' ').replace('\t', ' ')
            if len(row) < 20:
                row.append(value[:95]+'…' if len(value)>96 else value)
            clipped |= len(value)>96 or (len(row)>=20 and c==sep)
            field = []
            if c == '\n':
                if any(row) or len(row)>1:
                    if len(rows) == 150:
                        clipped = True
                        break
                    rows.append(row)
                row = []
        else:
            field.append(c)
    return rows, clipped


def table(rows):
    if not rows:
        return ''
    widths = [max(len(r[j]) if j<len(r) else 0 for r in rows)
              for j in range(max(map(len, rows)))]
    lines = ['  │  '.join(v.ljust(w) for v,w in zip(row,widths)).rstrip() for row in rows]
    if len(lines)>1:
        lines.insert(1, '──┼──'.join('─'*w for w in widths))
    return '\n'.join(lines)


_ENTITIES = {'amp':'&', 'quot':'"', 'apos':"'", 'lt':'<', 'gt':'>', 'nbsp':' ',
             'ndash':'–', 'mdash':'—', 'times':'×', 'micro':'µ', 'copy':'©', 'sigma':'σ'}
def unescape(text):
    try:
        from html import unescape as decode
    except ImportError:
        def entity(m):
            name = m[1]
            if name.startswith('#'):
                try:
                    code = int(name[2:],16) if name[1:2].lower()=='x' else int(name[1:])
                    if 31 < code <= 0x10ffff and not 0xd800 <= code <= 0xdfff:
                        return chr(code)
                except ValueError:
                    pass
            return _ENTITIES.get(name, m[0])
        return re.sub(r'&([#a-zA-Z0-9]{1,16});', entity, text)
    return decode(text).replace('\0',' ')


# Tokenize to text and known styles only. No browser, script engine, CSS, external
# resources, SVG, links, or raw user-supplied Pango markup.
_TAG = re.compile(r'<\s*(/?)\s*([a-zA-Z0-9]+)\b')
_ATTR = re.compile(r'''\s(src|alt)\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>]+))''', re.I)
def html_blocks(text, root, path):
    result, style, skip, line = [], [], None, []
    inline = []
    rows, row = None, None
    images = 0
    def flush():
        if line:
            value = ''.join(line)
            value = value.strip('\n') if 'pre' in style else ' '.join(value.split())
            if value:
                if row is not None:
                    if len(row)<16:
                        row.append(value[:80])
                else:
                    kind = next((k for k in ('h1','h2','h3','h4','pre') if k in style),'p')
                    if kind=='p' and inline and all(k==inline[0] for k in inline):
                        kind = inline[0]
                    result.append((kind,value))
            line.clear()
            inline.clear()
    text = re.sub(r'<!--.*?(?:-->|\Z)', '', text, flags=re.S)
    for count, token in enumerate(re.split(r'(<[^<>]{0,4096}>)', text)):
        if count>12000 or len(result)>600:
            result.append(('p','… Preview shortened'))
            break
        if not token:
            continue
        m = _TAG.match(token)
        if not m:
            if skip is None and not token.startswith(('<!','<?')):
                line.append(unescape(token))
                if token.strip():
                    inline.append(next((k for k in ('b','strong','em','i','code') if k in style),'p'))
            continue
        closing, tag = m[1], m[2].lower()
        if skip:
            if closing and tag==skip:
                skip = None
            continue
        if tag in ('head','script','style','iframe','object','svg','template','noscript','canvas','video','audio'):
            if not closing and not token.endswith('/>'):
                skip = tag
            continue
        if tag in ('p','div','br','li','section','article','hr','h1','h2','h3','h4','pre',
                   'table','td','th','tr','img'):
            flush()
        if tag in ('h1','h2','h3','h4','pre','b','strong','em','i','code'):
            if closing and tag in style:
                style.remove(tag)
            elif not closing and tag not in style:
                style.append(tag)
        elif tag=='li' and not closing:
            line.append('• ')
        elif tag=='table':
            if closing:
                if rows:
                    result.append(('pre',table(rows)[:TEXT_LIMIT]))
                rows, row = None, None
            else:
                rows = []
        elif tag=='tr' and rows is not None:
            if closing and row and len(rows)<100:
                rows.append(row)
            row = None if closing else []
        elif tag=='img' and not closing:
            attrs = {a[1].lower():unescape(a[2] or a[3] or a[4] or '') for a in _ATTR.finditer(token)}
            src = attrs.get('src','')
            if images<4 and os.path.splitext(src)[1].lower() in FORMATS:
                images += 1
                try:
                    loc, st = resolve(root, os.path.dirname(path), src)
                    result.append(('image',image(loc,st.st_size,750)))
                    continue
                except Exception:
                    pass
            result.append(('i',attrs.get('alt') or '[Image omitted]'))
    flush()
    return result


def _winget_dirs(base):
    """WinGet's known package locations, including a stale inherited PATH."""
    if not base or not os.path.isabs(base) or base.startswith(('//','\\\\')):
        return
    yield os.path.join(base,'Links')
    packages = os.path.join(base,'Packages')
    try:
        for folder in os.listdir(packages):
            if not re.fullmatch(r'oschwartz10612\.Poppler_Microsoft\.Winget\.Source_8wekyb3d8bbwe',folder,re.I):
                continue
            package = os.path.join(packages,folder)
            for sub in sorted(os.listdir(package),reverse=True):
                if re.fullmatch(r'poppler-[0-9.\-]+',sub,re.I):
                    yield os.path.join(package,sub,'Library','bin')
    except OSError:
        return


def _exe(name):
    # Do not let a notebook's working directory choose the executable.
    folders = os.environ.get('PATH','').split(os.pathsep)
    if os.name == 'nt':
        # Support one local Windows installation without changing global PATH.
        base = os.environ.get('LOCALAPPDATA')
        if base:
            folders.append(os.path.join(base,'Programs','poppler','Library','bin'))
            folders.extend(_winget_dirs(os.path.join(base,'Microsoft','WinGet')))
        programs = os.environ.get('ProgramFiles')
        if programs:
            folders.extend(_winget_dirs(os.path.join(programs,'WinGet')))
    for folder in folders:
        folder = folder.strip('"')
        if not os.path.isabs(folder) or folder.startswith(('//','\\\\')):
            continue
        candidate = os.path.join(folder, name + ('.exe' if os.name=='nt' else ''))
        if os.path.isfile(candidate) and os.access(candidate,os.X_OK):
            return candidate


def pdf(path, page):
    import subprocess
    with open(path,'rb') as f:
        if b'%PDF-' not in f.read(1024):
            raise Unavailable('Not a valid PDF header.')
    info, render = _exe('pdfinfo'), _exe('pdftoppm')
    if not (info and render):
        raise Unavailable('PDF preview needs Poppler (pdfinfo and pdftoppm) on PATH. '
                          'Restart Zim after installation, or use Open to view the original.')
    env = os.environ.copy()
    env['LC_ALL'] = 'C'
    # Frozen Zim may set the dynamic loader path to its own GTK bundle.
    if 'LD_LIBRARY_PATH_ORIG' in env:
        env['LD_LIBRARY_PATH'] = env['LD_LIBRARY_PATH_ORIG']
    def run(args):
        try:
            return subprocess.run(args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL, timeout=10, check=True, env=env,
                cwd=os.path.dirname(args[0]), creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)).stdout
        except subprocess.TimeoutExpired:
            raise Unavailable('PDF rendering timed out. Use Open for the full document.')
        except OSError:
            raise Unavailable('Could not launch %s. Check the Poppler installation.' % os.path.basename(args[0]))
        except subprocess.CalledProcessError as error:
            raise Unavailable('%s failed (code %s). Check for a damaged or protected PDF or missing Poppler dependencies.'
                              % (os.path.basename(args[0]),error.returncode))
    meta = run([info,path])
    m = re.search(rb'^Pages:\s+(\d+)\s*$',meta,re.M)
    if not m or int(m[1]) < 1:
        raise Unavailable('No readable PDF pages.')
    pages = int(m[1])
    page = min(page,pages)
    raw = run([render,'-f',str(page),'-l',str(page),'-scale-to','1800','-singlefile','-png',path])
    loader = GdkPixbuf.PixbufLoader.new_with_type('png')
    loader.write(raw)
    loader.close()
    return loader.get_pixbuf(),page,pages


def shared(session):
    # The presenter creates a separate root HoverSession for each slide panel.
    stores = session.plugin._preview_caches
    if session.notebook not in stores:
        stores[session.notebook] = {True: FileCache(), False: FileCache(), 'web': OrderedDict()}
    return stores[session.notebook]


def file_location(root, folder, link):
    if link[1]=='pptx' and not link[0].startswith(('./','../')):
        # Only the approved deck is handed to resolve(), never an entire
        # directory of external attachments. Match the HOME used by Zim.
        path = link[0]
        if path.startswith('~/'):
            home = os.environ.get('HOME') or os.path.expanduser('~')
            path = os.path.join(home,path[2:])
        if not os.path.isabs(path) or path.replace('\\','/').startswith('//'):
            return None,None,link
        folder,leaf = os.path.split(os.path.normpath(path))
        return folder,folder,(leaf,link[1],link[2])
    if link[0].startswith('~/Downloads/'):
        root = folder = os.path.join(os.environ.get('HOME') or os.path.expanduser('~'), 'Downloads')
        link = (link[0][12:],link[1],link[2])
    return root,folder,link


class FileCache:
    """Only accessed by the corresponding single worker. Never cache HTML dependencies."""
    def __init__(self):
        self.items = OrderedDict()
        self.cost = 0
        self.decks = OrderedDict()
        self.prepared = OrderedDict()

    def load(self, root, folder, link, refresh=False, prepare=False):
        name, ext, page = link
        path, st = resolve(root,folder,name)
        key = (path,st.st_mtime_ns,st.st_size,page)
        if refresh:
            for old in list(self.prepared):
                if old[0]==path:
                    del self.prepared[old]
            old_deck = self.decks.pop(path,None)
            if old_deck:
                old_deck.close()
            for old in list(self.items):
                if old[0]==path:
                    self.cost -= self.items.pop(old)[0]
        if key in self.items:
            self.items.move_to_end(key)
            result = self.items[key][1]
            if prepare:
                self.remember(key,result)
            return result
        if key in self.prepared:
            self.prepared.move_to_end(key)
            r = self.prepared[key]
            if r.kind in ('image','pdf'):
                loader = GdkPixbuf.PixbufLoader.new_with_type('png')
                loader.write(r.content)
                loader.close()
                return r._replace(content=loader.get_pixbuf())
            return r
        pages = 1
        if '.'+ext in FORMATS:
            kind = 'image'
            data = image(path,st.st_size)
            note = 'First frame' if ext=='gif' else 'Image'
        elif ext=='pptx':
            from .deckpreview import slide
            result = slide(path,st,page,self.decks)
            kind,data,note,page,pages = result.kind,result.content,result.note,result.page,result.pages
        elif ext=='pdf':
            if st.st_size > MAX_PDF:
                raise Unavailable('PDF exceeds 64 MiB. Use Open for the original.')
            data,page,pages = pdf(path,page)
            kind,note = 'pdf','PDF'
        else:
            text, clipped = read_text(path)
            if ext in ('csv','tsv'):
                rows,short = csv_rows(text,ext)
                data, kind = table(rows), 'table'
                if len(data)>TEXT_LIMIT:
                    data = data[:TEXT_LIMIT].rsplit('\n',1)[0]
                    clipped = True
                note = '%d rows · %d columns' % (len(rows),max(map(len,rows),default=0))
                clipped |= short
            elif ext in ('html','htm'):
                data,kind,note = html_blocks(text,root,path),'html','Static HTML'
            else:
                data,kind,note = text,'text',('Markdown source' if ext in ('md','markdown') else 'Text')
            if clipped:
                note += ' · shortened'
        result = Result(path,kind,data,note,page,pages)
        if kind!='html':
            cost = len(data)*4 if isinstance(data,str) else data.get_byte_length()
            self.items[key] = cost,result
            self.cost += cost
            while self.cost > CACHE_LIMIT or len(self.items)>24:
                self.cost -= self.items.popitem(last=False)[1][0]
        if prepare:
            self.remember(key,result)
        return result

    def remember(self,key,result):
        # A separate, bounded bank of compressed pages survives ordinary zoom/navigation.
        if result.kind not in ('image','pdf','slides'):
            return
        if result.kind!='slides':
            ok, raw = result.content.save_to_bufferv('png',[],[])
            if not ok:
                return
            result = result._replace(content=raw)
        self.prepared[key] = result
        self.prepared.move_to_end(key)
        while len(self.prepared)>80 or sum(len(r.content) for r in self.prepared.values())>64*1024*1024:
            self.prepared.popitem(last=False)
