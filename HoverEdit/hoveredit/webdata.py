# SPDX-License-Identifier: GPL-2.0-or-later
"""Read static page content only after a deliberate button click. No browser context."""
import os
import re
import tempfile
import subprocess
from collections import namedtuple
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlsplit, urljoin, urlunsplit, quote
from . import reader, webarticle
from .filedata import Unavailable, unescape, _exe

WEB_WORKER = ThreadPoolExecutor(max_workers=2,thread_name_prefix='HoverEdit-web')
IMAGE_WORKER = ThreadPoolExecutor(max_workers=3,thread_name_prefix='HoverEdit-figures')
Card = namedtuple('Card','title description image host blocks pictures partial',defaults=((),(),False))
MAX_HTML = 1024*1024
MAX_IMAGE = 1536*1024


def destination(url):
    try:
        if len(url)>4096 or '\\' in url or any(ord(c)<32 for c in url):
            raise ValueError()
        u = urlsplit(url)
        host = (u.hostname or '').lower()
        if not host.isascii():
            host = host.encode('idna').decode('ascii')
        port = {'http':80,'https':443}.get(u.scheme)
        if not port or u.username is not None or u.port not in (port,None):
            raise ValueError()
        if (len(host)>253 or not re.fullmatch(r'(?:[a-z0-9-]{1,63}\.)+[a-z]{2,63}',host)
            or host.endswith(('.internal','.localhost','.local','.test','.invalid','.home','.lan','.onion','.arpa'))):
            raise ValueError()
    except (ValueError,UnicodeError):
        raise Unavailable('Use a public HTTP or HTTPS address on a standard port.')
    path = quote(u.path or '/',safe="/!$&'()*+,;=:@-._~%")
    query = quote(u.query,safe="/?!$&'()*+,;=:@-._~%")
    return urlunsplit((u.scheme,host,path,query,'')),host,port


def route(host,port):
    # Respect configured HTTP(S) proxies. A proxy performs its own DNS lookup.
    import socket
    from ipaddress import ip_address
    scheme = 'https' if port==443 else 'http'
    proxy = os.environ.get(scheme+'_proxy') or (os.environ.get('HTTPS_PROXY') if port==443 else None)
    if proxy:
        from urllib.request import proxy_bypass_environment
        if not proxy_bypass_environment(host):
            # curl reads these from its environment. Do not copy proxy credentials
            # to the process command line.
            return []
    try:
        addresses = socket.getaddrinfo(host,port,type=socket.SOCK_STREAM)
    except OSError:
        raise Unavailable('Cannot resolve this site. Check your internet connection.')
    valid = []
    for _,_,_,_,addr in addresses:
        a = ip_address(addr[0])
        if not a.is_global or a.is_multicast or a.is_reserved or a.is_loopback or a.is_link_local:
            raise Unavailable('Local and private addresses are excluded.')
        valid.append(str(a) if a.version==4 else '[%s]'%a)
    if not valid:
        raise Unavailable('Cannot resolve this site.')
    return ['--resolve','%s:%d:%s'%(host,port,next((x for x in valid if not x.startswith('[')),valid[0]))]


def download(url,limit):
    url,host,port = destination(url)
    if os.name=='nt':
        tool = os.path.join(os.environ.get('SystemRoot',r'C:\Windows'),'System32','curl.exe')
    else:
        tool = _exe('curl')
    if not tool or not os.path.isfile(tool):
        raise Unavailable('Web previews require curl. Open the link in your browser instead.')
    # Send the URL through stdin, not a command line. No .curlrc, no shell,
    # no cookies, no redirects by curl. Revalidate each Location separately.
    # Stop reading at a fixed prefix even if there is no Content-Length, the
    # server ignores ranges, or it sends a large page. Keep one byte as a flag.
    with tempfile.TemporaryDirectory(prefix='hoveredit-get-') as tmp:
        image=limit==MAX_IMAGE
        args=[tool,'-q','--globoff','--silent','--proto','=http,https',
              '--max-time','9' if image else '18','--connect-timeout','6' if image else '10',
              '--dump-header','headers','--user-agent','HoverEdit/0.11.3',
              *route(host,port),'--config','-']
        try:
            with subprocess.Popen(args,cwd=tmp,stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)) as p:
                try:
                    p.stdin.write(('url = "'+url+'"\n').encode('ascii'))
                    p.stdin.close()
                    data=p.stdout.read(limit+1)
                    if len(data)<=limit:
                        p.wait(timeout=2)
                finally:
                    if p.poll() is None:
                        p.kill()
                    p.wait()
        except (OSError,subprocess.TimeoutExpired):
            raise Unavailable('Web request timed out or curl could not start.')
        if p.returncode and len(data)<=limit:
            if p.returncode==28:
                raise Unavailable('Request timed out. Try again or open the link in your browser.')
            raise Unavailable('Cannot fetch this site (curl %s). Try Open in browser.'%p.returncode)
        with open(os.path.join(tmp,'headers'),'rb') as f:
            headers=f.read(65536).decode('latin1').replace('\r\n','\n')
        # A proxy can precede the origin response with a CONNECT status.
        replies=[h for h in headers.split('\n\n') if h.startswith('HTTP/')]
        if not replies:
            raise Unavailable('No HTTP response. Try Open in browser.')
        lines=replies[-1].splitlines()
        status=int(lines[0].split()[1])
        fields={}
        for line in lines[1:]:
            key,_,value=line.partition(':')
            fields[key.lower()]=value.strip()
        if status in (301,302,303,307,308):
            return status,fields,b''
        if not 200<=status<300:
            raise Unavailable('The site returned HTTP %d. Use Open in browser.'%status)
        if image and len(data)>limit:
            raise Unavailable('Image exceeds preview limits.')
        return status,fields,data


def get(url,limit):
    for _ in range(4):
        url,host,port=destination(url)
        status,fields,data=download(url,limit)
        if status not in (301,302,303,307,308):
            return url,fields.get('content-type','').lower(),data
        target,newhost,newport=destination(urljoin(url,fields.get('location','')))
        if newhost.removeprefix('www.')!=host.removeprefix('www.') or (port==443 and newport!=443):
            raise Unavailable('This link redirects to another site or a less secure address. Open it in your browser.')
        url=target
    raise Unavailable('Too many redirects for a web card.')


ATTR = re.compile(r'''\s(property|name|content)\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>]+))''',re.I)
def metadata(source):
    return _metadata(reader.clean(source))


def _metadata(source):
    def plain(text,n):
        return ' '.join(unescape(re.sub(r'<[^<>]{0,1024}>',' ',text)).split())[:n]
    meta={}
    for tag in re.finditer(r'<meta\s[^<>]{0,8192}>',source,re.I):
        attrs={m[1].lower():(m[2] or m[3] or m[4] or '') for m in ATTR.finditer(tag[0])}
        key = (attrs.get('property') or attrs.get('name') or '').lower()
        if key and attrs.get('content'):
            meta.setdefault(key,attrs['content'])
    m=re.search(r'<title(?:\s[^>]*)?>(.*?)</title\s*>',source,flags=re.I|re.S)
    title = meta.get('og:title') or meta.get('twitter:title') or (m[1] if m else '')
    desc = meta.get('og:description') or meta.get('description') or meta.get('twitter:description') or ''
    if not desc:
        for m in re.finditer(r'<p(?:\s[^>]*)?>(.*?)</p\s*>',source,re.I|re.S):
            desc=plain(m[1],420)
            if len(desc)>55:
                break
    return plain(title,180),plain(desc,420),unescape(meta.get('og:image') or meta.get('twitter:image') or '')


def thumbnail(data):
    fmt='png' if data.startswith(b'\x89PNG\r\n\x1a\n') else 'jpeg' if data.startswith(b'\xff\xd8\xff') else None
    if not fmt:
        return None
    with tempfile.TemporaryDirectory(prefix='hoveredit-image-') as tmp:
        name=os.path.join(tmp,'thumbnail.'+fmt)
        with open(name,'wb') as f:
            f.write(data)
        from .media import _decode
        return _decode(name,fmt,504,430,full=True)


def _picture(item):
    url,caption=item
    try:
        _,typ,data=get(url,MAX_IMAGE)
        if typ.split(';')[0].strip() in ('image/jpeg','image/png') and len(data)<=MAX_IMAGE:
            pic=thumbnail(data)
            if pic and max(pic.get_width(),pic.get_height())>=32:
                return pic,caption
    except Exception:
        # A broken illustration must not discard the article.
        pass
    return None


def fetch(url,progress=None):
    try:
        final,mime,raw=get(url,MAX_HTML)
        if mime.split(';')[0].strip() not in ('text/html','application/xhtml+xml'):
            raise Unavailable('Only HTML pages support web cards. Open the original link.')
        partial=len(raw)>MAX_HTML
        source=reader.clean(raw[:MAX_HTML].decode('utf-8-sig','replace'))
        if partial and source.rfind('<')>source.rfind('>'):
            source=source[:source.rfind('<')]
        title,desc,img=_metadata(source)
        if webarticle.wikipedia(final):
            source=webarticle.body(source)
            article=webarticle.prose(source) or source
        else:
            article=source
        content=reader.blocks(article,final,title)
        candidates=webarticle.images(source,final,img,destination)
        host=urlsplit(final).hostname
        if candidates and progress and (title or desc or content):
            progress(Card(title or host,desc,None,host,content,(),partial))
        pictures=tuple(p for p in IMAGE_WORKER.map(_picture,candidates) if p)
        if not (title or desc or content or pictures):
            raise Unavailable('No static page text found. This site may need JavaScript or a sign-in.')
        return Card(title or host,desc,pictures[0][0] if pictures else None,host,content,pictures,partial)
    except Unavailable:
        raise
    except ImportError as e:
        raise Unavailable('The installed Python runtime lacks %s. Use Open in browser.'%e.name)
    except Exception as e:
        raise Unavailable('Could not read the web card. Open the link in your browser.') from e


def remember(cache,url,card):
    cache[url]=card
    cache.move_to_end(url)
    # Bound decoded pixel storage across all previews of this notebook.
    def cost(item):
        return sum(pic.get_rowstride()*pic.get_height() for pic,_ in item.pictures)
    size=sum(cost(item) for item in cache.values())
    while len(cache)>64 or size>32*1024*1024:
        size-=cost(next(iter(cache.values())))
        cache.popitem(last=False)
