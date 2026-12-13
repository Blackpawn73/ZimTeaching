# SPDX-License-Identifier: GPL-2.0-or-later
"""Move structured rows using the same rich buffer representation as Zim undo."""
from collections import deque
import logging
from gi.repository import GLib
from zim.gui.pageview.serialize import (
    TextBufferInternalContents, textbuffer_internal_insert_at_cursor as insert,
    textbuffer_internal_serialize_range as serialize,
)
from zim.gui.pageview.textbuffer import TextBuffer
from .branch import Plan, marker

log = logging.getLogger('zim.plugins.zimfold')


def prepare(plan):
    b = plan.m.buf
    tokens = []
    plain = []
    last = b.get_end_iter()
    final = last.get_line() if not last.starts_line() else None
    for dest, src in enumerate(plan.lines, plan.start):
        a, z = b.get_line_bounds(src)
        line = a.get_slice(z)
        data = list(serialize(b, a, z)._data)
        if src in plan.depth and plan.depth[src] != plan.levels[src]:
            key = 'indent' if plan.kind == 'li' else 'level'
            idx = next(i for i,t in enumerate(data) if t[0] == plan.kind)
            data[idx] = (plan.kind, dict(data[idx][1], **{key:plan.depth[src]}))
        if plan.labels.get(src) != plan.bullets.get(src):
            old, new = plan.bullets[src], plan.labels[src]
            idx = next(i for i,t in enumerate(data) if t[0] == 'T')
            text = data[idx][1]
            if not text.startswith(old) or not line.startswith(old):
                raise ValueError('Unexpected list marker')
            data[idx] = ('T', new + text[len(old):])
            line = new + line[len(old):]
        if src == final and dest != final:
            data.append(('T','\n'))
            line += '\n'
        elif src != final and dest == final:
            idx = max(i for i,t in enumerate(data) if t[0] == 'T')
            text = data[idx][1]
            if not text.endswith('\n') or not line.endswith('\n'):
                raise ValueError('Cannot transfer the final line ending safely')
            if text == '\n':
                data.pop(idx)
            else:
                data[idx] = ('T', text[:-1])
            line = line[:-1]
        tokens.extend(data)
        plain.append(line)
    # Exercise rich-object restoration before touching the user's buffer.
    scratch = TextBuffer(b.notebook, b.page)
    result = TextBufferInternalContents(tokens)
    insert(scratch, result)
    if scratch.get_slice(*scratch.get_bounds(), True) != ''.join(plain):
        raise ValueError('Reconstructed text differs from the requested edit')
    return result, serialize(scratch, *scratch.get_bounds())


def snapshot(m):
    b = m.buf
    return (set(m.marks), [(mark,b.get_iter_at_mark(mark).get_line())
            for mark,_ in m.zoom.history if not mark.get_deleted()])


def restore(m, state, mapping, cursor, open_parent=None):
    folds, history = state
    b = m.buf
    for mark, old in history:
        if not mark.get_deleted():
            b.move_mark(mark, m._at(mapping.get(old,old)))
    for mark in m.marks.values():
        if not mark.get_deleted():
            b.delete_mark(mark)
    m.marks = {mapping.get(n,n): b.create_mark(None,m._at(mapping.get(n,n)),False)
               for n in folds if n != open_parent}
    if folds:
        m._changed_folds()
    if m.pending:
        GLib.source_remove(m.pending)
    m.pending = None
    m.refresh()
    m.busy = True
    try:
        line, offset = cursor
        it = m._at(line)
        end = it.copy()
        if not end.ends_line():
            end.forward_to_line_end()
        it.forward_chars(min(offset, end.get_line_offset()))
        if not it.has_tag(m.tag) and not m.zoom.outside(it):
            b.place_cursor(it)
    finally:
        m.busy = False


class Editor:
    def __init__(self, model):
        self.m = model
        self.edits = deque(maxlen=100)
        self.replay = None

    def apply(self, view, op):
        m = self.m
        b = m.buf
        if (m.busy or not view.tv.get_editable() or view.tv.get_buffer() is not b
                or b.get_has_selection() or getattr(b.page, 'readonly', False)):
            return False
        m.sync()
        pos = b.get_insert_iter()
        line = pos.get_line()
        if not marker(b, line):
            return False
        try:
            plan = Plan(m,line)
            if not plan.build(op):
                return False
            data, expected = prepare(plan)
        except Exception:
            log.exception('ZimFold could not prepare the branch edit')
            return False
        old = (line, pos.get_line_offset())
        diff = len(plan.labels.get(line) or '') - len(plan.bullets.get(line) or '')
        new = (plan.mapping.get(line,line),max(0,old[1]+diff) if old[1] else 0)
        state = snapshot(m)
        a, z = m._at(plan.start), m._at(plan.finish)
        previous = b.undostack.stack[-1] if b.undostack.stack else None
        m.busy = True
        try:
            # The replacement already carries final labels. Suppress line-merge
            # autoformatting during this operation, just as native undo does.
            with b.user_action:
                with b.do_pre_delete_range.blocked(), b.do_post_delete_range.blocked():
                    b.delete(a,z)
                b.place_cursor(m._at(plan.start))
                try:
                    insert(b, data)
                except Exception:
                    # A failing third-party object may interrupt an insert
                    # after begin-insert-tree. Finish the partial undo record.
                    if b._insert_tree_in_progress:
                        b.emit('end-insert-tree')
                    raise
                actual = serialize(b, m._at(plan.start), b.get_insert_iter())
                if actual != expected and actual.to_xml() != expected.to_xml():
                    raise ValueError('Live insert differed from the preflight buffer')
        except Exception:
            log.exception('Branch edit failed, rolling back the user action')
            stack = b.undostack.stack
            if stack and stack[-1] is not previous and stack[-1] and stack[-1][0][0] == -1:
                b.undostack.undo()
                # Never offer a partial operation for redo.
                if b.undostack.undo_count == 1:
                    stack.pop()
                    b.undostack.undo_count = 0
            restore(m, state, {}, old)
            return False
        finally:
            m.busy = False
        if b.undostack.stack:
            opened = plan.open_parent if plan.open_parent in state[0] else None
            self.edits.append((b.undostack.stack[-1],plan.mapping,old,new,opened))
        restore(m,state,plan.mapping,new,plan.open_parent)
        view.tv.scroll_mark_onscreen(b.get_insert())
        return True

    def before_replay(self, b, a, z):
        # Undo/redo both replay a delete followed by an insert. Track the
        # exact native action group, without replacing Zim's undo methods.
        u = b.undostack
        if not self.edits or not u.block_count or not u.undo_count:
            return False
        group = u.stack[-u.undo_count]
        for record, mapping, old, new, opened in reversed(self.edits):
            if record is group and len(group) == 2:
                # Redo removes the original text. When lengths are identical
                # compare native content, which also captures style-only edits.
                current = serialize(b,a,z)
                redo = current == group[0][3] or current.to_xml() == group[0][3].to_xml()
                if not redo and current != group[1][3] and current.to_xml() != group[1][3].to_xml():
                    return False
                state = snapshot(self.m)
                if not redo and opened is not None:
                    state[0].add(opened)
                self.replay = (state, mapping if redo else {v:k for k,v in mapping.items()},
                               new if redo else old, opened if redo else None)
                self.m.busy = True
                return True
        return False

    def end_insert(self, b):
        if self.replay:
            params, self.replay = self.replay, None
            self.m.busy = False
            restore(self.m, *params)
