# SPDX-License-Identifier: GPL-2.0-or-later
"""Extract bounded plain text, including on runtimes without html.parser."""
import re
from urllib.parse import urlsplit
from .filedata import unescape

# Skip raw script/style text before tokenizing. Never interpret CSS, evaluate
# scripts, read local paths or put source fragments into Pango markup.
_RAW = re.compile(r'<!--.*?(?:-->|\Z)|<(script|style)\b[^>]*>.*?(?:</\1\s*>|\Z)', re.I|re.S)
_TAG = re.compile(r'<(/?)([a-zA-Z][\w:-]*)\b([^<>]{0,16384})>')
_ATTR = re.compile(r"""\s(href|aria-hidden|role|hidden)\b(?:\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>]+)))?""",re.I)
_SKIP = set('head title script style nav footer aside form button template iframe svg canvas noscript select textarea dialog'.split())
_VOID = set('area base br col embed hr img input link meta param source track wbr'.split())
_BREAK = set('div address article main section header ul ol dl dd dt p pre figure figcaption blockquote hr li tr h1 h2 h3 h4 h5 h6'.split())
_MAX = 24000

def clean(source):
    return _RAW.sub(' ',source.replace('\x00',' '))

def blocks(source, url, title):
    site = urlsplit(url)
    index = re.fullmatch(r'(/[\w.-]+/[\w.-]+/discussions)(?:/categories/[\w.-]+)?/?',site.path) if site.hostname=='github.com' else None
    topic = re.compile(r'(?:https://github\.com)?'+re.escape(index[1])+r'/(\d{1,15})/?') if index else None
    topics = {}
    anchor = None
    text = []
    result = []
    style = 'text'
    remaining = _MAX
    skip = None
    depth = 0
    main = False

    def append(value):
        if not skip:
            if remaining:
                text.append(value)
            if anchor:
                anchor[1].append(value)

    def flush():
        nonlocal remaining,style
        if text:
            value = ' '.join(unescape(''.join(text)).split())
            text.clear()
            if value and value!=title and (not result or result[-1][1]!=value):
                if len(value)>min(2000,remaining):
                    value = value[:min(2000,remaining)-1]+'…'
                result.append((style,value,''))
                remaining = 0 if len(result)>=80 else remaining-len(value)
        style = 'text'

    pos = 0
    for m in _TAG.finditer(source):
        append(source[pos:m.start()])
        pos = m.end()
        closing,tag,attrs = m[1],m[2].lower(),m[3]
        if skip:
            if tag==skip:
                depth += -1 if closing else 1
                if not depth:
                    skip = None
            continue
        if not closing and tag not in _VOID:
            fields = {a[1].lower():a[2] or a[3] or a[4] or '' for a in _ATTR.finditer(attrs)}
            if tag in _SKIP or 'hidden' in fields or fields.get('aria-hidden')=='true' or fields.get('role')=='navigation':
                if not attrs.endswith('/'):
                    skip,depth = tag,1
                continue
            if not main and (tag=='main' or fields.get('role')=='main'):
                result.clear()
                text.clear()
                remaining,main = _MAX,True
        if topic and tag=='a':
            if closing and anchor:
                key,parts = anchor
                value = ' '.join(unescape(''.join(parts)).split())[:320]
                if value and not value.isdecimal() and len(topics)<60:
                    topics.setdefault(key,value)
                anchor = None
            elif not closing:
                match = topic.fullmatch(fields.get('href',''))
                anchor = (match[1],[]) if match else None
        if tag in _BREAK:
            flush()
            if not closing:
                if tag in ('h1','h2','h3','h4','h5','h6','dt'):
                    style = 'heading'
                elif tag=='li':
                    style = 'bullet'
        elif tag in ('br','td','th'):
            append(' ')
    append(source[pos:])
    flush()
    if topics:
        return tuple(('topic',value,'https://github.com'+index[1]+'/'+key) for key,value in topics.items())
    return tuple(result)
