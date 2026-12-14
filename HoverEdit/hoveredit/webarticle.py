# SPDX-License-Identifier: GPL-2.0-or-later
"""Static article text and candidate illustrations. No file or network access."""
import re
from urllib.parse import urlsplit, urljoin
from .filedata import unescape, Unavailable

def wikipedia(url):
    host=urlsplit(url).hostname or ''
    return host=='wikipedia.org' or host.endswith('.wikipedia.org')

def body(source):
    start=re.search(r'''<div\b[^<>]{0,2048}\bid=["']mw-content-text["']|<section\b[^<>]{0,1024}\bdata-mw-section-id=["']0["']''',source,re.I)
    if start:
        source=source[start.start():]
    # Parsoid stores template source, including HTML, in quoted attributes.
    source=re.sub(r"""\sdata-(?:mw|parsoid)=(?:'[^']*'|"[^"]*")""",'',source)
    return source

def prose(source):
    # Exclude table data, footnote markers and page controls from the excerpt.
    source=re.sub(r'<sup\b[^>]*(?:\breference\b|\bcite_ref|mw-ref)[^>]*>.*?(?:</sup>|\Z)','',source,flags=re.I|re.S)
    source=re.sub(r'<(sup|sub)\b[^>]*>([^<>]{1,60})</\1>',lambda m: ('^' if m[1]=='sup' else '_')+m[2],source)
    source=re.sub(r'<(table|nav|style|figure|annotation)\b[^>]*>.*?(?:</\1\s*>|\Z)',' ',source,flags=re.I|re.S)
    source=re.sub(r'<math\b[^>]*>.*?(?:</math\s*>|\Z)',' [formula] ',source,flags=re.I|re.S)
    source=re.sub(r'<span\b[^>]{0,2048}class="mw-editsection"[^>]*>.*?(?:</span>|\Z)','',source,flags=re.I|re.S)
    parts=[]
    for m in re.finditer(r'<(p|h[234]|li)\b[^>]*>(.*?)(?:</\1\s*>|\Z)',source,re.S|re.I):
        tag=m[1].lower()
        text=re.sub(r'<[^<>]*>','',m[2]).strip()
        if tag!='p' and not parts:
            continue
        if text:
            parts.append('<%s>%s</%s>'%(tag,text,tag))
        if len(parts)>=82:
            break
    return ''.join(parts)

_ATTR=re.compile(r"""\s(src|alt|width|height|data-src)\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>]+))""",re.I)
def images(source,final,meta,validate):
    """Allow same origin plus two Wikimedia image hosts on Wikipedia only."""
    wiki=wikipedia(final)
    origin=validate(final)[1:]
    found={}
    def add(src,caption):
        if not src or len(src)>4096:
            return
        try:
            url,host,port=validate(urljoin(final,src))
            path=urlsplit(url).path
            if (host,port)!=origin:
                if not (wiki and port==443 and host in ('upload.wikimedia.org','thumb.wikimedia.org')
                        and path.startswith('/wikipedia/') and path.lower().endswith(('.jpg','.jpeg','.png'))):
                    return
                url=url.split('?')[0]
            key=path.rsplit('/',2)[-2] if wiki and '/thumb/' in path else path if wiki else url
            found.setdefault(key,(url,caption[:240]))
        except (ValueError,Unavailable):
            return
    for m in re.finditer(r'<img\s[^<>]{1,16384}>',source,re.I):
        a={f[1].lower():unescape(f[2] or f[3] or f[4] or '') for f in _ATTR.finditer(m[0])}
        if any(re.fullmatch(r'\d{1,8}',a.get(k,'')) and int(a[k])<65 for k in ('width','height')):
            continue
        src=a.get('data-src') or a.get('src','')
        if re.search(r'(?i)\.(?:svg|gif|webp|avif|ico)(?:\?|$)|(?:/|[-_.])(?:icon|logo|avatar|signature|pixel|badge)(?:[-_.]|/)',src):
            continue
        cap=re.match(r'(?:\s*</(?:a|span)>)*\s*<figcaption\b[^>]*>(.{0,4000}?)</figcaption>',source[m.end():m.end()+4300],re.S|re.I)
        caption=' '.join(unescape(re.sub('<[^<>]*>','',cap[1])).split()) if cap else a.get('alt','')
        add(src,caption)
        if len(found)==3:
            break
    if not found or not wiki:
        add(meta,'')
    return tuple(found.values())[:3]
