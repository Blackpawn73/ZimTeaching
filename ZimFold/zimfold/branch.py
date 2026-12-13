# SPDX-License-Identifier: GPL-2.0-or-later
"""Plan an outline edit using original line numbers as stable identities."""
import re
from zim.gui.pageview.textbuffer import increase_list_bullet

ORDERED = re.compile(r'^(?:[0-9]+|[a-zA-Z])\.$')


def marker(buf, line):
    if line < 0 or line >= buf.get_line_count():
        return None
    for tag in buf.get_iter_at_line(line).get_tags():
        kind = getattr(tag, 'zim_tag', None)
        if kind == 'h':
            return 'h', int(tag.zim_attrib['level'])
        if kind == 'li':
            return 'li', int(tag.zim_attrib['indent'])
    return None


def family(bullet):
    if not bullet or not ORDERED.fullmatch(bullet):
        return None
    return 'number' if bullet[0].isdigit() else 'letter'


def children(order, levels):
    groups, parents, stack = {}, {}, []
    for line in order:
        level = levels[line]
        while stack and levels[stack[-1]] >= level:
            stack.pop()
        parent = stack[-1] if stack else None
        parents[line] = parent
        groups.setdefault(parent, []).append(line)
        stack.append(line)
    return groups, parents


def runs(lines, bullets):
    group = []
    style = None
    for line in lines:
        kind = family(bullets[line])
        if group and kind != style:
            yield group
            group = []
        if kind:
            group.append(line)
        style = kind
    if group:
        yield group


def seed(lines, bullets):
    # A prior single-line swap might have left B,A,C or 2,1,3.
    # Preserve valid non-one starts, including Z -> a as defined by Zim.
    labels = [bullets[n] for n in lines]
    if all(increase_list_bullet(a) == b for a,b in zip(labels, labels[1:])):
        return labels[0]
    if labels[0][0].isdigit():
        return min(labels, key=lambda b: int(b[:-1]))
    if all(x[0].isupper() == labels[0][0].isupper() for x in labels):
        return min(labels)
    return labels[0]


class Plan:
    """Only the changed interval is replaced. Indices in order are source lines."""
    def __init__(self, m, line):
        b = m.buf
        self.line = line
        self.m = m
        self.kind, self.level = marker(b, line)
        self.levels = {}
        self.bullets = {}
        self.open_parent = None
        end = b.get_end_iter()
        self.stop = end.get_line() + int(not end.starts_line())
        if self.kind == 'li':
            start = line
            while start and (marker(b, start-1) or (None,))[0] == 'li':
                start -= 1
            for n in range(start, self.stop):
                tag = marker(b, n)
                if not tag or tag[0] != 'li':
                    break
                self.levels[n] = tag[1]
                self.bullets[n] = b.get_bullet(n)
            self.stop = max(self.levels) + 1
        else:
            for n in range(self.stop):
                tag = marker(b, n)
                if tag and tag[0] == 'h':
                    self.levels[n] = tag[1]
        self.orig = list(self.levels)
        self.order = self.orig[:]
        if self.kind == 'li' and not self.bullets.get(line):
            raise ValueError('Incomplete list marker')
        self.labels = self.bullets.copy()
        self.depth = self.levels.copy()
        self.groups, self.parents = children(self.orig, self.levels)
        self.parent = self.parents[line]

    def end(self, line):
        i = self.orig.index(line)+1
        while i < len(self.orig) and self.levels[self.orig[i]] > self.levels[line]:
            i += 1
        return i

    def renumber(self, dest, repair):
        # Seed each affected sibling run from its old first position.
        # A nested list has its own counter and travels with its parent.
        starts = {}
        old_runs = {}
        for parent in {self.parent, dest}:
            for group in runs(self.groups.get(parent, ()), self.bullets):
                first = seed(group, self.bullets)
                for n in group:
                    starts[n] = first
                    old_runs[n] = group
        after, _ = children(self.order, self.depth)
        for parent in {self.parent, dest}:
            old = self.groups.get(parent, [])
            new = after.get(parent, [])
            if old == new and not repair:
                continue
            for group in runs(new, self.labels):
                if repair and self.line not in group:
                    continue
                if not repair and self.line not in group and old_runs.get(group[0]) == group:
                    continue
                base = next((starts[n] for n in group if n != self.line and n in starts), None)
                if base is None:
                    base = self.labels[group[0]]
                    if dest == self.parent:
                        base = starts.get(group[0], base)
                for n in group:
                    self.labels[n] = base
                    base = increase_list_bullet(base)

    def build(self, op):
        line = self.line
        pos = self.orig.index(line)
        end = self.end(line)
        branch = self.orig[pos:end]
        siblings = self.groups[self.parent]
        rank = siblings.index(line)
        prev = siblings[rank-1] if rank else None
        dest = self.parent
        zoom = self.m.zoom.root
        if zoom and line == zoom.line and op != 'renumber':
            return False
        if op in ('up', 'down'):
            index = rank + (-1 if op == 'up' else 1)
            if not 0 <= index < len(siblings):
                return False
            other = siblings[index]
            if self.levels[other] != self.level:
                return False
            if self.kind == 'li' and family(self.bullets[line]) != family(self.bullets[other]):
                return False
            if op == 'up':
                start = self.orig.index(other)
                self.order[start:end] = branch + self.orig[start:pos]
            else:
                stop = self.end(other)
                self.order[pos:stop] = self.orig[end:stop] + branch
        elif op in ('indent','outdent'):
            if op == 'indent':
                if prev is None or self.levels[prev] != self.level:
                    return False
                dest = prev
                self.open_parent = prev
                delta = 1
            else:
                if self.parent is None or (zoom and self.parent == zoom.line):
                    return False
                dest = self.parents[self.parent]
                delta = self.levels[self.parent] - self.level
                if self.kind == 'h' and self.parent == 0 and self.levels[0] == 1:
                    return False
                # Leave later siblings with the old parent.
                stop = self.end(self.parent)
                self.order[pos:stop] = self.orig[end:stop] + branch
            for n in branch:
                self.depth[n] += delta
                if self.kind == 'h' and not 1 <= self.depth[n] <= 6:
                    return False
            if self.kind == 'li' and family(self.bullets[line]):
                if op == 'outdent':
                    style = self.bullets[self.parent]
                    self.labels[line] = style if family(style) else ('1.' if family(self.bullets[line]) == 'number' else 'a.')
                else:
                    kids = self.groups.get(dest, [])
                    last = self.bullets[kids[-1]] if kids else None
                    if family(last):
                        self.labels[line] = increase_list_bullet(last)
                    else:
                        self.labels[line] = 'a.' if family(self.bullets[dest]) == 'number' else '1.'
        elif op != 'renumber' or self.kind != 'li' or not family(self.bullets[line]):
            return False
        if self.kind == 'li':
            self.renumber(dest, op == 'renumber')
        spans = dict(zip(self.orig, self.orig[1:] + [self.stop]))
        changed = [i for i,n in enumerate(self.order) if self.orig[i] != n or
                   self.depth[n] != self.levels[n] or self.labels.get(n) != self.bullets.get(n)]
        if not changed:
            return False
        self.start = self.orig[changed[0]]
        self.finish = spans[self.orig[changed[-1]]]
        self.lines = [r for n in self.order[changed[0]:changed[-1]+1] for r in range(n,spans[n])]
        if zoom and (self.start <= zoom.line or self.finish > zoom.end):
            return False
        self.mapping = {n:self.start+i for i,n in enumerate(self.lines)}
        return True
