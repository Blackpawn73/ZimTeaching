# SPDX-License-Identifier: GPL-2.0-or-later
"""Bound a draft to a Zim source revision and commit through the notebook API."""
from dataclasses import dataclass
import hashlib
import logging
import re
from zim.formats import heading_to_anchor
from zim.formats.wiki import Parser, Dumper, bullet_pattern, parse_header_lines, WIKI_FORMAT_VERSION
from zim.notebook.operations import ongoing_operation
from .blocks import BlockIndex
from .excerpt import MAX_BYTES
from .resolver import KIND_PAGE, resolve_target, source_size

log = logging.getLogger('zim.plugins.hoveredit')


class Refused(Exception):
    """Explain a failure to the author without modifying the draft."""


def wiki(tree):
    return ''.join(Dumper().dump(tree)) if tree is not None else ''


@dataclass(frozen=True)
class Region:
    before: str
    value: str
    after: str
    line: bool
    label: str

    def replace(self, value):
        if not value.strip():
            raise Refused('Empty excerpt. Use the source page to delete it.')
        if self.line and ('\n' in value or '\r' in value):
            raise Refused('A marked paragraph or list item must stay on one line.')
        if '\x00' in value or '\ufffc' in value:
            raise Refused('Unsupported pasted object. Paste plain text instead.')
        return self.before + value + self.after


def region(body, anchor, idx):
    """Match the parser's section order and exact native ID before slicing wiki text."""
    if not anchor:
        raise Refused('Use a section or marked line for inline edits.')
    if idx.counts[anchor] > 1:
        raise Refused('Duplicate ID. Fix it on the source page.')
    block = idx.explicit.get(anchor) if idx.counts[anchor] else idx.implicit.get(anchor)
    if not block:
        raise Refused('Source block missing. Refresh the link.')
    if not block.level:
        markers = list(re.finditer(r'\{\{id:\s+' + re.escape(anchor) + r'\s*\}\}', body))
        if len(markers) != 1:
            raise Refused('Ambiguous anchor. Open the source instead.')
        i = markers[0].start()
        a = body.rfind('\n', 0, i)+1
        z = body.find('\n', markers[0].end())
        z = len(body) if z < 0 else z
        if body[markers[0].end():z].strip():
            raise Refused('The ¶ marker must be at the end of the line.')
        prefix = re.match(r'\t*(?:' + bullet_pattern + r')?', body[a:i]).group()
        a += len(prefix)
        value = body[a:i].rstrip()
        if not value or '{{id:' in value:
            raise Refused('Use the source for this anchor layout.')
        return Region(body[:a], value, body[a+len(value):], True,
                      'List item' if prefix.strip() else 'Paragraph')

    heads = [h for h in idx.blocks if h.level]
    if not idx.counts[anchor] and sum(heading_to_anchor(h.title) == anchor for h in heads) != 1:
        raise Refused('Repeated heading. Mark it with a unique ID first.')
    # Refuse ambiguous source coordinates, e.g. heading-like lines in a code example.
    starts = list(re.finditer(r'(?m)^(={2,})[ \t]+\S.*(?:\n|$)', body))
    if len(starts) != len(heads) or any(
            7-min(6,len(m[1])) != h.level for m,h in zip(starts,heads)):
        raise Refused('Cannot verify section boundaries. Use the source page.')
    k = heads.index(block)
    a = starts[k].end()
    z = next((starts[j].start() for j in range(k+1,len(heads))
              if heads[j].level <= block.level), len(body))
    # Preserve a traditional ID placed by itself under a heading.
    marker = re.match(r'[ \t]*(?:\{\{id:[ \t]+[\w-]+[ \t]*\}\}[ \t]*)+\n', body[a:z])
    if marker:
        a += marker.end()
    while a < z and body[a] == '\n':
        a += 1
    while z > a and body[z-1] == '\n':
        z -= 1
    return Region(body[:a], body[a:z], body[z:], False, block.title)


def protected(tokens):
    """Do not add, remove, reorder or retarget objects and explicit IDs from a card."""
    parts = []
    inside = None
    for k, v in tokens:
        if inside:
            parts.append((k, v))
            if k == '/' and v == inside:
                inside = None
        elif k in ('anchor','img','object','table','line'):
            parts.append((k, v))
            inside = k
    return parts


def check_size(value):
    if len(value) > 16000 or value.count('\n') >= 250:
        raise Refused('Large section. Use the full editor.')


def proposed(objects, anchor, span, value, files=None):
    check_size(value)
    body = span.replace(value)
    if len(body.encode('utf8')) > MAX_BYTES:
        raise Refused('Page too large. Use the full editor.')
    tree = Parser().parse(body)
    canonical = wiki(tree)
    # Equality makes the candidate tree the parse of the canonical text too.
    if canonical != body:
        raise Refused('Zim would change the block boundary or markup. Check the draft.')
    index = BlockIndex(tree)
    check = region(canonical, anchor, index)
    if (check.line != span.line or check.before != span.before or check.after != span.after
            or check.value != value):
        raise Refused('Zim would change the block boundary or markup. Check the draft.')
    candidate = protected(index.tokens)
    if files is not None:
        candidate = files.normalize(candidate)
    if objects != candidate:
        raise Refused('Keep images, objects and IDs unchanged. Edit them on the source page.')
    return tree, canonical, index


def snapshot(page):
    f = page.source_file
    if not f.exists() or source_size(page) > MAX_BYTES:
        raise Refused('Source missing or too large. Copy your changes before leaving.')
    data = f.read_binary()
    if len(data) > MAX_BYTES:
        raise Refused('Page too large. Use the full editor.')
    return hashlib.sha256(data).digest(), data


def digest(page):
    return snapshot(page)[0]


def disk_text(data):
    return data.decode('utf-8-sig').replace('\r\n', '\n').replace('\r', '\n').replace('\x00', '')


@dataclass(frozen=True)
class Saved:
    key: tuple
    sha: bytes
    index: BlockIndex


def allowed(view):
    s = view.session
    return (not view.closed and not s._shutdown and s.settings().enable_editing
            and not s._host_readonly() and not view.nb.readonly
            and not view.pv.readonly and view.tv.get_editable())


def guard(view, target, key=None):
    if not allowed(view):
        raise Refused('Editing is disabled or this view is read-only.')
    if not target or target.kind != KIND_PAGE or not target.anchor:
        raise Refused('Choose a heading or a marked block.')
    page = target.page
    if page.readonly or not page.source_file.iswritable():
        raise Refused('Source is read-only.')
    if view.pv.page.isequal(page):
        raise Refused('Same page. Edit the original in this window.')
    if ongoing_operation(view.nb):
        raise Refused('Zim is busy. Retry when saving has finished.')
    for root in list(view.session.plugin._sessions):
        if root.notebook is not view.nb:
            continue
        if root.host.page and root.host.page.isequal(page):
            raise Refused('Source is open in another window. Close it and retry.')
        if any(node.editor.page is page for node in root.visible_levels()):
            raise Refused('Close the open source preview and retry.')
    buf = page.get_textbuffer()
    if page.modified or (buf is not None and buf.get_modified()):
        raise Refused('Source has unsaved changes. Save it before retrying.')
    if key is not None and key != (page.name, target.anchor, page.source_file.path):
        raise Refused('The link target moved. Copy the draft and reopen it.')


@dataclass
class Revision:
    key: tuple
    sha: bytes
    body: str
    span: Region
    objects: list

    @classmethod
    def read(cls, view, target):
        guard(view, target)
        page = target.page
        sha, data = snapshot(page)
        tree = page.get_parsetree()
        if tree is None:
            raise Refused('Source is empty.')
        body = wiki(tree)
        # Zim may trust an unchanged modification time. Check actual disk contents too.
        text = disk_text(data)
        disk_tree = Parser().parse(text, file_input=True)
        disk = wiki(disk_tree)
        if disk != body or digest(page) != sha:
            raise Refused('Source differs from disk. Reload it in Zim.')
        raw, meta = parse_header_lines(text)
        if raw != body or meta.get('Wiki-Format', WIKI_FORMAT_VERSION) != WIKI_FORMAT_VERSION:
            disk_tree = Parser().parse(body)
        index = BlockIndex(disk_tree)
        span = region(body, target.anchor, index)
        if not span.value.strip():
            raise Refused('Empty section. Add text on the source page first.')
        check_size(span.value)
        return cls((page.name, target.anchor, page.source_file.path), sha, body, span,
                   protected(index.tokens))

    def commit(self, view, href, value, files=None, restore=None):
        """Refuse concurrent edits, even to another part of the same source."""
        # Do not let get_page() reload a changed file into a busy editor.
        prior = getattr(view.nb, '_page_cache', {}).get(self.key[0])
        if prior is not None:
            buf = prior.get_textbuffer()
            if prior.modified or (buf is not None and buf.get_modified()):
                raise Refused('Source has unsaved changes. Save it before retrying.')
            if digest(prior) != self.sha:
                raise Refused('Source changed. Copy your draft, then reopen the excerpt.')
        target = resolve_target(view.nb, view.pv.page, href)
        guard(view, target, self.key)
        page = target.page
        original = page.get_parsetree()
        if (page is not prior and digest(page) != self.sha) or wiki(original) != self.body:
            raise Refused('Source changed. Copy your draft, then reopen the excerpt.')
        # Undo uses the original protected sequence only with a verified saved
        # digest and the exact previous text held by the card.
        objects = self.objects if restore is None else restore
        tree, expected, index = proposed(objects, target.anchor, self.span, value, files)
        guard(view, target, self.key)
        if digest(page) != self.sha:
            raise Refused('Source changed. Save blocked.')
        if files is not None and files.used:
            try:
                files.publish(view.nb, page)
                guard(view, target, self.key)
                if digest(page) != self.sha:
                    raise Refused('Source changed. Save blocked.')
            except FileExistsError as exc:
                files.rollback()
                raise Refused('Attachment name already exists. Reinsert it to choose a new name.') from exc
            except OSError as exc:
                files.rollback()
                raise Refused('Could not write an attachment. Check permissions and disk space.') from exc
            except Exception:
                files.rollback()
                raise
        try:
            page.set_parsetree(tree)
            if digest(page) != self.sha:
                raise Refused('Source changed. Save blocked.')
            view.nb.store_page(page)
        except Exception as exc:
            # Zim can fail after writing (e.g. during the index update).
            # Never retry automatically or silently overwrite a newer disk copy.
            log.warning('Inline store failed for %s', page.name, exc_info=True)
            try:
                current = digest(page)
                if current == self.sha:
                    if files is not None:
                        files.rollback()
                    buf = page.get_textbuffer()
                    if buf is not None:
                        buf.set_modified(False)
                    page.set_parsetree(original)
                    page.set_modified(False)
                else:
                    page.reload_textbuffer()
                    view.refresh()
                    raise Refused('Disk changed during save. Check the source before retrying.')
            except Refused:
                raise
            except Exception:
                log.exception('Could not restore the page after a failed inline save')
                raise Refused('Check the source and copy your draft before leaving.') from exc
            raise Refused('Save failed. Draft retained. Retry or copy the text.') from exc

        try:
            guard(view, target, self.key)
            sha, data = snapshot(page)
            raw, meta = parse_header_lines(disk_text(data))
            # The exact candidate already passed parse, round-trip and region checks.
            # Verify both the stored bytes and live page, including plugin hooks.
            if (raw != expected or meta.get('Wiki-Format') != WIKI_FORMAT_VERSION
                    or wiki(page.get_parsetree()) != expected or digest(page) != sha):
                raise Refused('Source changed after saving.')
            return Saved(self.key, sha, index)
        except Exception as exc:
            raise Refused('Save returned, but verification failed. Check the source.') from exc
