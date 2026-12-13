# SPDX-License-Identifier: GPL-2.0-or-later
"""One nonrecursive, rich projection of a Zim page or heading."""
from collections import namedtuple
from html import escape
from zim.formats import increase_list_iter
from .blocks import BlockIndex
from .resolver import KIND_PAGE, KIND_MISSING, source_size

MAX_BYTES = 256 * 1024
MAX_TEXT = 6000
MAX_LINES = 100
BULLETS = {'*': '•', 'unchecked-box': '☐', 'checked-box': '☑',
           'xchecked-box': '☒', 'migrated-box': '→', 'transmigrated-box': '←'}


Media = namedtuple('Media', 'src width height equation alt')
Projection = namedtuple('Projection', 'parts media')
MAX_IMAGES = 6
# Each string is a trusted, fixed pair of Pango tags. Source text only
# enters the renderer through escape(). Never interpret wiki XML as Pango.
STYLES = {
    'h': ('<b>', '</b>'), 'strong': ('<b>', '</b>'),
    'emphasis': ('<i>', '</i>'), 'strike': ('<s>', '</s>'),
    'mark': ('<span background="#ffe599" foreground="#292207">', '</span>'),
    'sup': ('<sup>', '</sup>'), 'sub': ('<sub>', '</sub>'),
    'code': ('<tt>', '</tt>'), 'pre': ('<tt>', '</tt>'),
    'link': ('<u>', '</u>'), 'tag': ('<b>', '</b>'),
}


def dimension(val):
    try:
        return max(0, min(int(val), 20000))
    except (ValueError, TypeError, OverflowError):
        return 0


def _text(tokens):
    pieces, styles, lists, span = [], [], [], []
    chars = breaks = images = 0
    skip = None
    clipped = False

    def flush():
        if span:
            pieces.append(''.join(span))
            span.clear()

    def add(text):
        nonlocal chars, breaks, clipped
        if not text:
            return
        text = str(text)
        if chars + len(text) > MAX_TEXT:
            text = text[:MAX_TEXT-chars]
            clipped = True
        if breaks + text.count('\n') >= MAX_LINES:
            text = '\n'.join(text.split('\n')[:MAX_LINES-breaks])
            clipped = True
        chars += len(text)
        breaks += text.count('\n')
        escaped = escape(text, quote=False)
        for style in reversed(styles):
            a, z = STYLES[style]
            escaped = a + escaped + z
        span.append(escaped)

    for kind, data in tokens:
        if clipped:
            break
        if skip:
            if kind == '/' and data == skip:
                skip = None
            continue
        if kind == 'T':
            add(data)
        elif kind in STYLES:
            styles.append(kind)
        elif kind == '/' and data in STYLES and styles:
            styles.pop()
        elif kind in ('ul', 'ol'):
            lists.append(str(data.get('start', '1')) if kind == 'ol' else None)
        elif kind == 'li' and lists:
            label = BULLETS.get(data.get('bullet'), '•')
            if lists[-1] is not None:
                label = lists[-1] + '.'
                lists[-1] = increase_list_iter(lists[-1]) or '1'
            add('    ' * (len(lists) - 1) + label + ' ')
        elif kind == '/' and data in ('ul', 'ol') and lists:
            lists.pop()
        elif kind == 'img' or (kind == 'object' and str(data.get('type')).startswith('image+')):
            eq = data.get('type') == 'image+equation'
            if images < MAX_IMAGES and data.get('src'):
                flush()
                pieces.append(Media(str(data['src']), dimension(data.get('width')),
                                    dimension(data.get('height')), eq, str(data.get('alt') or '')[:80]))
                images += 1
            else:
                add('[Equation]' if eq else '[Image]')
            skip = kind
        elif kind in ('object', 'table', 'line'):
            add({'table': '[Table]\n', 'line': '──────────\n'}.get(kind, '[Object]\n'))
            skip = kind
    if clipped:
        span.append('\n<i>… Open the source to read more.</i>')
    flush()
    if pieces and isinstance(pieces[-1], str):
        pieces[-1] = pieces[-1].rstrip()
    return Projection(tuple(pieces), images) if images or chars else 'This section is empty.'


def excerpt(target, host, batch=None):
    if target.kind == KIND_MISSING:
        return 'Source page missing. Check the link or hover over it to create the page.'
    if target.kind != KIND_PAGE:
        return 'Cannot read this reference. Check the link.'
    if not target.anchor and target.path.name == host.name:
        return 'This link points to the current page. Choose a heading instead.'
    page = target.page
    buf = page.get_textbuffer()
    if (buf is not None and buf.get_char_count() > MAX_BYTES) or (
            buf is None and source_size(page) > MAX_BYTES):
        return 'Source too large for an inline preview. Open the source to read it.'
    # Page.get_parsetree() can acknowledge pending edits. A live buffer must
    # be read directly, without changing its state, selection or undo history.
    index = batch.get(page.name) if batch is not None else None
    if index is None:
        tree = buf.get_parsetree() if buf is not None else page.get_parsetree()
        index = BlockIndex(tree)
        if batch is not None and len(batch) < 4 and len(index.tokens) <= 20000:
            batch[page.name] = index
    return project(target, index)


def project(target, index):
    """Project a verified source without touching the notebook or filesystem."""
    if target.anchor and index.counts[target.anchor] > 1:
        return 'Duplicate ID. Remove the extra anchor on the source page.'
    tokens = index.select(target.anchor)
    if tokens is None:
        return 'Heading or block not found. Check the source link and anchor.'
    return _text(tokens)
