# SPDX-License-Identifier: GPL-2.0-or-later
"""One interpretation of native Zim anchors for searching and rendering."""
from collections import Counter
from dataclasses import dataclass
from zim.formats import heading_to_anchor, increase_list_iter


@dataclass
class Block:
    start: int
    end: int
    level: int
    title: str
    ids: list
    marker: tuple = ()


class BlockIndex:
    """Short-lived index of a parse tree. No notebook, buffer or GTK references."""
    def __init__(self, tree):
        self.tokens = tokens = list(tree.iter_tokens()) if tree is not None else []
        self.blocks = []
        self.explicit = {}
        self.implicit = {}
        self.counts = Counter()
        headings = []
        lists = []
        marker = ()
        line = 0
        ids = []
        following = None
        current = None
        ignored = None
        for i, (kind, data) in enumerate(tokens):
            if kind in ('img', 'object', 'table') and data and data.get('id'):
                self.counts[data['id']] += 1
            if ignored:
                if kind == '/' and data == ignored:
                    ignored = None
                    line = i + 1
                continue
            if kind in ('pre', 'table') or (kind == 'object' and not str(data.get('type')).startswith('image+')):
                ignored = kind
                ids, following, marker = [], None, ()
                continue
            if kind == 'h':
                level = int(data['level'])
                while headings and headings[-1].level >= level:
                    headings.pop().end = i
                current = Block(i, len(tokens), level, '', [])
                self.blocks.append(current)
                headings.append(current)
                following = None
            elif kind == '/' and data == 'h':
                current.title = self._title(current.start, i)
                self.implicit.setdefault(heading_to_anchor(current.title), current)
                following, current = current, None
                line, ids, marker = i + 1, [], ()
            elif kind == 'anchor':
                name = data['name']
                self.counts[name] += 1
                (current.ids if current else ids).append(name)
            elif kind in ('ul', 'ol'):
                lists.append(str(data.get('start', 1)) if kind == 'ol' else None)
            elif kind == '/' and data in ('ul', 'ol') and lists:
                lists.pop()
            elif kind == 'li' and lists:
                line, following = i, None
                if lists[-1] is None:
                    marker = ('ul', {})
                else:
                    marker = ('ol', {'start': lists[-1]})
                    lists[-1] = increase_list_iter(lists[-1]) or '1'
            elif kind == 'T' and data.endswith('\n') and current is None:
                if ids:
                    title = self._title(line, i + 1)
                    media = any(k in ('img', 'object') for k, _ in tokens[line:i + 1])
                    if following and not title and not media and not marker:
                        following.ids.extend(ids)
                    elif title or media:
                        self.blocks.append(Block(line, i + 1, 0, title or 'Image', ids, marker))
                line, ids, marker, following = i + 1, [], (), None
        if ids and current is None:
            title = self._title(line, len(tokens))
            if title:
                self.blocks.append(Block(line, len(tokens), 0, title, ids, marker))
            elif following:
                following.ids.extend(ids)
        for block in self.blocks:
            for name in block.ids:
                if self.counts[name] == 1:
                    self.explicit[name] = block

    def _title(self, start, end):
        return ''.join(v for k, v in self.tokens[start:end] if k == 'T').strip()

    def rows(self):
        for block in self.blocks:
            if not block.title:
                continue
            stable = next((name for name in block.ids if name in self.explicit), None)
            slug = heading_to_anchor(block.title) if block.level else ''
            if stable:
                yield block.level, block.title, stable, True
            elif slug and not self.counts[slug] and not self.implicit[slug].ids:
                # A later unmarked duplicate must never link to an earlier
                # explicitly addressed heading under its implicit slug.
                yield block.level, block.title, slug, False

    def select(self, anchor):
        if not anchor:
            return self.tokens
        block = self.explicit.get(anchor) if self.counts[anchor] else self.implicit.get(anchor)
        if block is None:
            return None
        view = self.tokens[block.start:block.end]
        if block.marker:
            view.insert(0, block.marker)
        return view
