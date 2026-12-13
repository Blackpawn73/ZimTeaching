# SPDX-License-Identifier: GPL-2.0-or-later
"""Temporary branch navigation. Never serialized as a page fold."""
from gi.repository import GLib
from .outline import containing


class Zoom:
    def __init__(self, model):
        self.model = model
        self.last_return = 'None'
        self.root = None
        self.end_mark = None
        self.history = []
        self.index = -1

    def path(self):
        if not self.root:
            return []
        return [s for s in self.model.items if s.line <= self.root.line < s.end]

    def _drop(self, entry):
        mark = entry[0]
        if not mark.get_deleted():
            self.model.buf.delete_mark(mark)

    def _track_end(self):
        # Zim inserts a newline, updates the cursor and only then finishes
        # auto-formatting the next bullet. Keep the exclusive end live
        # throughout that sequence, including the deferred outline refresh.
        b = self.model.buf
        end = self.model._at(self.root.end)
        if self.end_mark is None or self.end_mark.get_deleted():
            self.end_mark = b.create_mark(None, end, False)
        else:
            b.move_mark(self.end_mark, end)

    def clear(self):
        if self.end_mark is not None and not self.end_mark.get_deleted():
            self.model.buf.delete_mark(self.end_mark)
        self.end_mark = None
        for entry in self.history:
            self._drop(entry)
        self.root = None
        self.history.clear()
        self.index = -1

    def _resolve(self, entry, byline):
        mark, kind = entry
        if not mark.get_deleted():
            line = self.model.buf.get_iter_at_mark(mark).get_line()
            section = byline.get(line)
            if section and section.kind == kind:
                return section

    def refresh(self, byline):
        if not self.root:
            return
        self.root = self._resolve(self.history[self.index], byline)
        if not self.root:
            self.clear()
            return
        self._track_end()
        remaining = []
        for i, entry in enumerate(self.history):
            if self._resolve(entry, byline):
                remaining.append(entry)
                if i == self.index:
                    new_index = len(remaining) - 1
            else:
                self._drop(entry)
        self.history = remaining
        self.index = new_index

    def focus(self, line=None):
        m = self.model
        m.sync()
        if line is None:
            line = m.buf.get_insert_iter().get_line()
            target = containing(m.shown, line)
        else:
            target = next((s for s in m.items if s.line == line), None)
        if not target:
            return
        if target == self.root:
            self.up()
            return
        for entry in self.history[self.index+1:]:
            self._drop(entry)
        del self.history[self.index+1:]
        mark = m.buf.create_mark(None, m._at(target.line), False)
        self.history.append((mark, target.kind))
        if len(self.history) > 40:
            self._drop(self.history.pop(0))
        self.index = len(self.history)-1
        self._show(target)

    def _show(self, target):
        m = self.model
        self.root = target
        self._track_end()
        m.busy = True
        try:
            m.buf.place_cursor(m._at(target.line))
        finally:
            m.busy = False
        m._paint()
        for v in m.views:
            v.adjustment.set_value(v.adjustment.get_lower())

    def is_page_title(self, section):
        return (section.line == 0 and section.kind == 'heading' and section.level == 1
                and self.model._at(section.end).is_end())

    def ancestor(self, section):
        # Don't enter a second, visually identical zoom at the page title.
        if self.is_page_title(section):
            self.exit()
        else:
            self.focus(section.line)

    def up(self):
        self.model.sync()
        path = self.path()
        if len(path) > 1:
            self.ancestor(path[-2])
        elif path:
            self.exit()

    def move(self, step):
        m = self.model
        m.sync()
        pos = self.index + step
        if 0 <= pos < len(self.history):
            target = self._resolve(self.history[pos], {s.line:s for s in m.items})
            if target:
                self.index = pos
                self._show(target)

    def exit(self, reveal_all=False, source='Full page'):
        # A page switch can end zoom before Home is dispatched. Zim may
        # already have restored the cursor deep inside the previous list.
        m = self.model
        m.sync()
        self.last_return = source
        self.clear()
        if reveal_all:
            # Commit an outstanding user fold change before temporarily
            # expanding everything. Don't persist the expansion itself.
            if m.write_timer:
                GLib.source_remove(m.write_timer)
                m._flush()
            for mark in m.marks.values():
                if not mark.get_deleted():
                    m.buf.delete_mark(mark)
            m.marks.clear()
        # Rebuild only the visibility tag this model owns. Move the
        # cursor after the destination text becomes visible.
        m._paint(force=True)
        m.busy = True
        try:
            m.buf.place_cursor(m.buf.get_start_iter())
        finally:
            m.busy = False
        for v in list(m.views):
            if not v.dead and v.tv.get_buffer() is m.buf:
                v.tv.scroll_to_mark(m.buf.get_insert(), 0, True, 0, 0)
                v.tv.queue_draw()
                v.queue_layout()
        self._top()
        GLib.idle_add(self._top, priority=GLib.PRIORITY_LOW)

    def show_all(self):
        self.exit(reveal_all=True, source='Show entire page once')

    def _top(self):
        m = self.model
        if not self.root and m.views and m.buf.get_insert_iter().is_start():
            for v in list(m.views):
                if not v.dead and v.tv.get_buffer() is m.buf:
                    v.adjustment.set_value(v.adjustment.get_lower())
        return False

    def outside(self, it):
        if not self.root:
            return False
        b = self.model.buf
        start = self.history[self.index][0]
        if not start.get_deleted() and it.get_line() < b.get_iter_at_mark(start).get_line():
            return True
        if self.end_mark is None or self.end_mark.get_deleted():
            return False
        end = b.get_iter_at_mark(self.end_mark)
        return not end.is_end() and it.compare(end) >= 0

    def last_visible(self):
        """End of the final visible line if GTK hides the rest of the page."""
        if not self.root:
            return None
        m = self.model
        it = m.buf.get_end_iter()
        if not it.backward_char() or not it.has_tag(m.tag):
            return None
        if not it.starts_tag(m.tag):
            it.backward_to_tag_toggle(m.tag)
        if it.backward_char() and it.ends_line():
            return it

    def arrow(self, right):
        """Descend from the cursor, or go up. Leave ordinary word motion
        available when there is no corresponding navigation to perform."""
        m = self.model
        m.sync()
        if m.buf.get_has_selection():
            return False
        if not right:
            if not self.root:
                return False
            self.up()
            return True
        line = m.buf.get_insert_iter().get_line()
        target = containing(m.shown, line)
        if target is None or target == self.root:
            return False
        # An all-enclosing title alone provides no narrower view.
        if (target.line != line and target.line == 0
                and m._at(target.end).is_end() and target.kind == 'heading'):
            return False
        self.focus(target.line)
        return True

    def contents(self):
        if self.root:
            return [s for s in self.model.items if self.root.line < s.line < self.root.end]
        return self.model.items
