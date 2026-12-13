# SPDX-License-Identifier: GPL-2.0-or-later
"""A display-only folding layer shared by editors of one Zim buffer."""
from gi.repository import GLib
from . import state
from .zoom import Zoom
from .edit import Editor
from .outline import sections, branches, all_folds, visible, containing


def scan(buffer):
    # Read Zim's structural tags, including contiguous items sharing one
    # tag. Inline bold, plain text with leading spaces and code are ignored.
    end = buffer.get_end_iter()
    stop = end.get_line() + int(not end.starts_line())
    headings, lists = {}, {}
    it = buffer.get_start_iter()
    while not it.is_end():
        tags = [t for t in it.get_tags() if getattr(t, 'zim_tag', '') in ('h', 'li')]
        start = it.copy()
        if not it.forward_to_tag_toggle(None):
            it = end.copy()
        if not tags:
            continue
        first = start.get_line() + int(not start.starts_line())
        last = it.get_line() + int(not it.starts_line())
        for line in range(first, last):
            a = buffer.get_iter_at_line(line)
            z = a.copy()
            z.forward_line()
            title = a.get_text(z).strip()
            for tag in tags:
                attrs = getattr(tag, 'zim_attrib', {})
                if tag.zim_tag == 'h' and title:
                    headings[line] = (line, int(attrs['level']), title)
                elif tag.zim_tag == 'li':
                    label = title.lstrip('• ').strip() or 'List item'
                    lists[line] = (line, int(attrs['indent']), label[:100])
    items = sections(list(headings.values()), stop)
    items.extend(branches([row for n, row in lists.items() if n not in headings]))
    return sorted(items, key=lambda section: section.line)


class Model:
    def __init__(self, buffer, preferences):
        self.buf = buffer
        self.preferences = preferences
        self.path = state.state_path(buffer)
        self.before_clear = None
        self.reloading = False
        self.write_timer = None
        self.dirty = False
        self.views = set()
        self.tag = buffer.create_tag(None, invisible=True)
        self.marks = {}
        self.zoom = Zoom(self)
        self.editor = Editor(self)
        self.hidden = {}
        self.pending = None
        self.busy = False
        self.painted = False
        self.items = scan(buffer)
        self.shown = self.items
        self.handlers = [
            buffer.connect('changed', self._schedule),
            buffer.connect_after('end-insert-tree', self.editor.end_insert),
            buffer.connect('begin-insert-tree', self._begin_tree),
            buffer.connect_after('apply-tag', self._on_style),
            buffer.connect_after('remove-tag', self._on_style),
            buffer.connect_after('mark-set', self._on_mark),
            buffer.connect('insert-text', self._before_insert),
            buffer.connect('delete-range', self._before_delete),
        ]

        if preferences['remember']:
            lines = state.load(self.path, buffer, self.items)
            if lines:
                self._select_folds(lines, persist=False)

    def _changed_folds(self):
        if not self.path or not self.preferences['remember']:
            return
        self.dirty = True
        if not self.write_timer:
            self.write_timer = GLib.timeout_add(450, self._flush)

    def _flush(self):
        if self.dirty and self.preferences['remember']:
            self.sync()
            state.save(self.path, self.buf, self.items, self.marks)
        self.write_timer = None
        self.dirty = False
        return False

    def _on_style(self, buf, tag, start, end):
        if getattr(tag, 'zim_tag', None) in ('h', 'li', 'div'):
            self._schedule()

    def _schedule(self, *args):
        if not self.pending:
            self.pending = GLib.timeout_add(90, self.refresh)

    def sync(self):
        if self.pending:
            GLib.source_remove(self.pending)
            self.refresh()

    def refresh(self):
        self.pending = None
        self.items = scan(self.buf)
        byline = {s.line: s for s in self.items}
        self.zoom.refresh(byline)
        marks, self.marks = self.marks, {}
        if marks and not self.dirty:
            self._changed_folds()
        for mark in marks.values():
            if mark.get_deleted():
                continue
            line = self.buf.get_iter_at_mark(mark).get_line()
            if line in byline and line not in self.marks:
                self.marks[line] = mark
            else:
                self.buf.delete_mark(mark)
        saved, self.before_clear = self.before_clear, None
        reloading, self.reloading = self.reloading, False
        if saved and reloading and not self.buf.get_modified():
            self._select_folds(state.match(self.buf, self.items, saved))
        else:
            self._paint()
        return False

    def _at(self, line):
        if line >= self.buf.get_line_count():
            return self.buf.get_end_iter()
        return self.buf.get_iter_at_line(line)

    def _select_folds(self, lines, persist=True):
        if persist:
            self._changed_folds()
        for line in set(self.marks) - lines:
            self.buf.delete_mark(self.marks.pop(line))
        for line in lines - set(self.marks):
            self.marks[line] = self.buf.create_mark(None, self._at(line), False)
        self._paint()

    def toggle(self, line=None):
        self.sync()
        if line is None:
            line = self.buf.get_insert_iter().get_line()
        s = containing(self.shown, line)
        if s and s != self.zoom.root:
            self._select_folds(set(self.marks) ^ {s.line})

    def collapse_all(self):
        self.sync()
        if self.zoom.root:
            self._select_folds(set(self.marks) | {s.line for s in self.zoom.contents()})
        else:
            self._select_folds({s.line for s in all_folds(self.items)})

    def collapse_lists(self):
        self.sync()
        lists = {s.line for s in self.zoom.contents() if s.kind == 'list'}
        self._select_folds(set(self.marks) | lists)

    def expand_all(self):
        self.sync()
        self._select_folds(set(self.marks) - {s.line for s in self.zoom.contents()})

    def _matches(self, ranges):
        # GTK keeps tags aligned with edits. If the same text is still
        # hidden, avoid invalidating the height of the whole notebook page.
        expected = []
        for start, end in sorted((a.get_offset(), z.get_offset()) for a, z, _ in ranges):
            if start >= end:
                continue
            if expected and expected[-1][1] == start:
                expected[-1] = (expected[-1][0], end)
            else:
                expected.append((start, end))
        it = self.buf.get_start_iter()
        for start, end in expected:
            if not it.has_tag(self.tag) and not it.forward_to_tag_toggle(self.tag):
                return False
            if it.get_offset() != start:
                return False
            it.forward_to_tag_toggle(self.tag)
            if it.get_offset() != end:
                return False
        return not it.has_tag(self.tag) and not it.forward_to_tag_toggle(self.tag)

    def _paint(self, force=False):
        self.busy = True
        try:
            root = self.zoom.root
            self.shown = list(visible(self.zoom.contents(), self.marks))
            if root:
                self.shown.insert(0, root)
            b = self.buf
            active = bool(self.marks or root)
            ranges = []
            if active:
                if root:
                    ranges.extend(((b.get_start_iter(), self._at(root.line), root.line),
                                   (self._at(root.end), b.get_end_iter(), root.line)))
                for s in self.shown:
                    if s != root and s.line in self.marks:
                        ranges.append((self._at(s.line + 1), self._at(s.end), s.line))
            needs_layout = force or ((active or self.painted) and not self._matches(ranges))
            if needs_layout and (self.painted or force):
                b.remove_tag(self.tag, *b.get_bounds())
            self.painted = active
            if active:
                point = b.get_insert_iter()
                bounds = b.get_selection_bounds()
                for a, z, parent in ranges:
                    if a.compare(z) >= 0:
                        continue
                    if (a.compare(point) <= 0 and (point.compare(z) < 0 or z.is_end())) or (
                            bounds and bounds[0].compare(z) < 0 and bounds[1].compare(a) > 0):
                        dest = self._at(parent)
                        dest.forward_to_line_end()
                        b.place_cursor(dest)
                        point, bounds = dest, ()
                    if needs_layout:
                        b.apply_tag(self.tag, a, z)
            self.sync_widgets()
            for view in list(self.views):
                tv = view.tv
                if needs_layout:
                    view.sync_origin = True
                if needs_layout and tv.get_mapped() and tv.get_buffer() is b:
                    # GTK 3 can use stale line heights during hit testing before
                    # its validation idle runs. Revalidate the viewport now,
                    # without running a nested event loop.
                    self._validate(tv)
                view.queue_layout()
        finally:
            self.busy = False

    def _validate(self, tv):
        adjust = tv.get_vadjustment()
        adjust.emit('value-changed')
        if not self.painted:
            return
        # Also validate a short margin below the window for drag/tooltip
        # queries just outside the text area. Only move when that area
        # contains a newly invisible line with stale, nonzero height.
        rect = tv.get_visible_rect()
        it, top = tv.get_line_at_y(rect.y + rect.height)
        if it.is_end():
            return
        while top < rect.y + rect.height + 40:
            if it.has_tag(self.tag) and tv.get_line_yrange(it)[1] > 0:
                value = adjust.get_value()
                adjust.set_value(value + 48)
                adjust.set_value(value)
                break
            if not it.forward_line():
                break
            top = tv.get_line_yrange(it)[0]

    def sync_widgets(self):
        # GtkTextChildAnchor widgets have their own visibility. Restrict changes
        # to widgets actually hidden here, and keep show_all() from undoing it.
        hidden = set()
        if self.painted:
            for it, anchor in self.buf.list_objectanchors():
                if it.has_tag(self.tag):
                    hidden.update(anchor.get_widgets())
        for widget in set(self.hidden) - hidden:
            old_no_show, old_visible = self.hidden.pop(widget)
            if widget.get_parent() is not None:
                widget.set_no_show_all(old_no_show)
                widget.set_visible(old_visible)
        for widget in hidden:
            if widget not in self.hidden:
                self.hidden[widget] = (widget.get_no_show_all(), widget.get_visible())
            widget.set_no_show_all(True)
            widget.hide()

    def _touches(self, start, end):
        if start.has_tag(self.tag):
            return True
        test = start.copy()
        return test.forward_to_tag_toggle(self.tag) and test.compare(end) < 0

    def _on_mark(self, b, it, mark):
        if self.busy or not self.painted or mark.get_name() not in ('insert', 'selection_bound'):
            return
        bounds = b.get_selection_bounds()
        if (bounds and self._touches(*bounds)) or it.has_tag(self.tag) or self.zoom.outside(it):
            self.reveal(*(bounds or (it, it)))

    def reveal(self, a, z):
        if self.busy or not self.painted:
            return
        lo, hi = a.get_line(), z.get_line()
        if a.compare(z) < 0 and z.starts_line():
            hi -= 1
        leaving = self.zoom.outside(a) or self.zoom.outside(z)
        if leaving:
            self.zoom.clear()
        opened = {s.line for s in self.zoom.contents() if s.line in self.marks
                  and s.line <= hi and lo < s.end}
        if opened:
            self._select_folds(set(self.marks) - opened)
        elif leaving:
            self._paint()

    def _before_insert(self, b, it, text, length):
        if self.painted and not self.busy and (it.has_tag(self.tag) or self.zoom.outside(it) or it.get_line() in self.marks):
            self.reveal(it, it)

    def _begin_tree(self, b, interactive):
        if not self.busy and self.before_clear and not interactive and not b.get_char_count():
            self.reloading = True

    def _before_delete(self, b, a, z):
        if not self.busy and self.editor.before_replay(b,a,z):
            return
        if self.painted and not self.busy:
            # Zim reloads the same buffer when its object plugins change.
            # Only restore after an empty, non-interactive tree replacement.
            if a.is_start() and z.is_end() and not self.pending:
                self.before_clear = state.snapshot(b, self.items, self.marks)
            root = self.zoom.root
            if root and a.get_line() <= root.line < z.get_line() and (a.starts_line() or a.get_line() < root.line):
                self.zoom.clear()
                self._paint()
            self.reveal(a, z)

    def guard_key(self, backwards):
        if not self.painted:
            return False
        self.sync()
        bounds = self.buf.get_selection_bounds()
        if bounds:
            if self._touches(*bounds):
                self.reveal(*bounds)
                return True
            return False
        point = self.buf.get_insert_iter()
        other = point.copy()
        if backwards:
            other.backward_char()
        elif point.ends_line():
            other.forward_char()
        for it in (other, point):
            if it.has_tag(self.tag):
                self.reveal(it, it)
                return True
        return False

    def close(self):
        if self.write_timer:
            GLib.source_remove(self.write_timer)
            self._flush()
        if self.pending:
            GLib.source_remove(self.pending)
            self.pending = None
        for hid in self.handlers:
            self.buf.disconnect(hid)
        self.zoom.clear()
        self._select_folds(set(), persist=False)
        self.buf.get_tag_table().remove(self.tag)
