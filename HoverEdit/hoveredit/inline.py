# SPDX-License-Identifier: GPL-2.0-or-later
"""Inline excerpts live in TextView children. No text or object anchors are added on display."""
import logging
import os
import re
from collections import defaultdict, deque
from gi.repository import GLib, Gtk, Pango, GdkPixbuf
from zim.signals import ConnectorMixin
from .resolver import is_page_link, resolve_target, KIND_PAGE
from .excerpt import excerpt, project, Projection, Media
from .media import Thumbnails
from .icons import button as icon_button, symbol
from .revision import Revision, Refused, allowed
from .picker import PREFIX

log = logging.getLogger('zim.plugins.hoveredit')
MAX_CARDS = 24
GAP = 164
MEDIA_GAP = 272
EQUATION_GAP = 182
TEXT = Gtk.TextWindowType.TEXT
WINDOWS_MARKER = os.name == 'nt'


def references(buf):
    it = buf.get_start_iter()
    while True:
        match = it.forward_search(PREFIX, Gtk.TextSearchFlags(0), None)
        if not match:
            return
        start, it = match
        if not start.starts_line() or any(getattr(t, 'zim_tag', None) in ('pre', 'code', 'h') for t in start.get_tags()):
            continue
        tag = buf.get_link_tag(it)
        if tag is None or not it.begins_tag(tag):
            continue
        _, end = buf.get_tag_bounds(it, tag)
        if end.get_line() != start.get_line() or not end.ends_line():
            continue
        href = buf.get_link_data(it).get('href')
        if is_page_link(href):
            yield start.get_line(), href


class IllustratedText(Gtk.TextView):
    """Private, non-editable display buffer. Never attach it to a Zim page."""
    def __init__(self):
        super().__init__()
        self.set_editable(False)
        self.set_cursor_visible(False)
        self.set_can_focus(False)
        self.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        self.set_left_margin(5)
        self.set_right_margin(9)
        self.set_pixels_below_lines(2)
        css = Gtk.CssProvider()
        css.load_from_data(b'textview, textview text {background-color: transparent;}')
        self.get_style_context().add_provider(css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

    def get_text(self):
        b = self.get_buffer()
        return b.get_text(*b.get_bounds(), True)

    def render(self, projection, images, width):
        b = Gtk.TextBuffer()
        loaded = iter(images)
        for part in projection.parts:
            if isinstance(part, str):
                if part:
                    b.insert_markup(b.get_end_iter(), part, -1)
                continue
            pix = next(loaded, None)
            if pix is None:
                label = 'Equation' if part.equation else (part.alt or 'Image')
                b.insert(b.get_end_iter(), '[' + label + ' unavailable]')
            else:
                if pix.get_width() > width:
                    height = max(1, round(width * pix.get_height() / pix.get_width()))
                    pix = pix.scale_simple(width, height, GdkPixbuf.InterpType.BILINEAR)
                b.insert_pixbuf(b.get_end_iter(), pix)
        self.set_buffer(b)


class Card(Gtk.EventBox):
    def __init__(self, view, href):
        super().__init__()
        self.view, self.href, self.target = view, href, None
        self.anchor_mark = None
        self.position = self.projection = self.job = None
        self.busy = False
        self.serial = 0
        self.images = None
        self.gap = GAP
        self.draft = self.last_save = None
        self.connect('destroy', self._on_destroy)
        css = Gtk.CssProvider()
        css.load_from_data(b'* {background-color: mix(@theme_base_color, @theme_selected_bg_color, 0.065);'
                           b' border-left: 3px solid @theme_selected_bg_color; border-radius: 3px;}')
        self.get_style_context().add_provider(css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        box = self.box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
        self.add(box)
        bar = self.bar = Gtk.Box(spacing=4)
        bar.set_margin_top(7)
        bar.set_margin_start(7)
        bar.set_margin_end(7)
        self.title = Gtk.Label(xalign=0)
        self.title.set_ellipsize(Pango.EllipsizeMode.MIDDLE)
        self.title.get_style_context().add_class('dim-label')
        bar.pack_start(symbol('inline'), False, False, 2)
        bar.pack_start(self.title, True, True, 1)
        self.edit_button = Gtk.Button.new_with_label('Edit')
        self.edit_button.set_relief(Gtk.ReliefStyle.NONE)
        self.edit_button.set_can_focus(False)
        self.edit_button.set_no_show_all(True)
        self.edit_button.set_tooltip_text('Edit the linked block here')
        self.edit_button.connect('clicked', self.begin_edit)
        self.undo_button = icon_button('undo')
        self.undo_button.set_tooltip_text('Undo the last inline save on this card')
        self.undo_button.set_relief(Gtk.ReliefStyle.NONE)
        self.undo_button.set_can_focus(False)
        self.undo_button.set_no_show_all(True)
        self.undo_button.connect('clicked', self.undo_save)
        bar.pack_start(self.undo_button, False, False, 0)
        bar.pack_start(self.edit_button, False, False, 0)
        for icon, tooltip, func in (
                ('refresh', 'Refresh excerpt', view.refresh),
                ('open', 'Open source page', self.open_source)):
            button = icon_button(icon)
            button.set_relief(Gtk.ReliefStyle.NONE)
            button.set_tooltip_text(tooltip)
            button.set_can_focus(False)
            button.connect('clicked', func)
            bar.pack_start(button, False, False, 0)
        self.open_button = button
        box.pack_start(bar, False, False, 0)
        scroll = self.scroll = Gtk.ScrolledWindow()
        scroll.set_margin_start(7)
        scroll.set_margin_end(7)
        scroll.set_margin_bottom(7)
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroll.set_can_focus(False)
        self._label()
        box.pack_start(scroll, True, True, 0)
        box.show_all()
        self.set_no_show_all(True)

    # GTK delivers pointer events to the inner editor first. Unconsumed
    # events would otherwise continue to the enclosing Zim TextView, which
    # grabs focus on press and can activate an underlying link on release.
    # Leave wheel events alone so the outer page can still scroll.
    def do_button_press_event(self, event):
        return True

    def do_button_release_event(self, event):
        return True

    def do_motion_notify_event(self, event):
        return True

    def anchor(self, it):
        # Right gravity keeps the mark with the marker when Enter is
        # pressed immediately before it. This never inserts a character.
        if self.anchor_mark is None or self.anchor_mark.get_deleted():
            self.anchor_mark = self.view.buf.create_mark(None, it, False)
        else:
            self.view.buf.move_mark(self.anchor_mark, it)

    def line(self):
        mark = self.anchor_mark
        if mark is not None and not mark.get_deleted():
            return self.view.buf.get_iter_at_mark(mark).get_line()
        return -1

    def _on_destroy(self, *args):
        if self.anchor_mark is not None and not self.anchor_mark.get_deleted():
            self.anchor_mark.get_buffer().delete_mark(self.anchor_mark)
        self.anchor_mark = None
        if self.draft:
            try:
                self.draft.preserve()
            except Exception:
                log.exception('Could not preserve the inline draft')
            self.draft.disconnect()
            self.draft = None
        self._cancel()

    def actions(self):
        t = self.target
        enabled = bool(t and t.kind == KIND_PAGE and t.anchor and isinstance(self.projection, Projection)
                       and t.path.name != self.view.pv.page.name and not t.page.readonly and allowed(self.view))
        self.edit_button.set_visible(enabled)
        self.undo_button.set_visible(enabled and self.last_save is not None)

    def message(self, msg):
        self.title.set_text(msg)
        self.title.set_tooltip_text(msg)

    def begin_edit(self, *args):
        if self.draft:
            return
        from .inlineedit import Draft, EDIT_GAP
        try:
            revision = Revision.read(self.view, self.target)
            draft = Draft(self, revision)
        except Refused as exc:
            self.message(str(exc))
            return
        except Exception:
            log.exception('Cannot create inline draft')
            self.message('Cannot edit this block here. Open the source.')
            return
        self.display_gap = self.gap
        if self.busy:
            self.suspend()
        self.draft = draft
        self.bar.hide()
        self.scroll.hide()
        self.box.pack_start(draft.widget, True, True, 0)
        draft.widget.show_all()
        self.view.change_gap(self, 194 if revision.span.line else EDIT_GAP)
        draft.tv.grab_focus()

    def end_edit(self, saved=None):
        draft, self.draft = self.draft, None
        self.view.tv.grab_focus()
        draft.widget.destroy()
        self.bar.show()
        self.scroll.show()
        self.view.change_gap(self, self.display_gap)
        if saved is not None:
            self.view.apply_saved(saved)
        else:
            # Even a cancelled draft may have outlived a source change.
            self.view.invalidate(draft.base.key[0])

    def undo_save(self, *args):
        if not self.last_save or self.draft:
            return
        key, sha, previous, objects = self.last_save
        try:
            revision = Revision.read(self.view, self.target)
            if revision.key != key or revision.sha != sha:
                raise Refused('Source changed. Undo blocked.')
            saved = revision.commit(self.view, self.href, previous, restore=objects)
        except Refused as exc:
            self.message(str(exc))
            return
        except Exception:
            log.exception('Could not undo the inline save')
            self.message('Could not undo. Check the source.')
            return
        self.last_save = None
        self.actions()
        self.view.apply_saved(saved)

    def _label(self):
        self.body = Gtk.Label(xalign=0, yalign=0)
        self.body.set_margin_start(5)
        self.body.set_margin_end(9)
        self.body.set_line_wrap(True)
        self.body.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
        self.body.set_width_chars(1)
        self.body.set_max_width_chars(1)
        self.scroll.add(self.body)

    def do_size_allocate(self, rect):
        # GTK can send a transient 1x1 allocation when a folded child of
        # a popup first becomes visible. Use the already reserved rectangle
        # for this fixed-size overlay so its margins cannot go negative.
        if self.position and (rect.width <= 1 or rect.height <= 1):
            rect = rect.copy()
            rect.width, rect.height = self.position[2], self.gap - 12
        Gtk.EventBox.do_size_allocate(self, rect)

    def _cancel(self, *args):
        self.serial += 1
        if self.job:
            self.job.cancel()
        self.job = None
        self.busy = False
        self.images = None

    def update(self, target, content, local_save=False):
        if self.draft:
            if not self.draft.working and (not target or target.kind != KIND_PAGE or content != self.projection):
                self.draft.notice('Source refreshed. Save will check for conflicts.')
            return
        self.target = target
        if target and target.path and re.fullmatch(r'he-[0-9a-f]{16}', target.anchor or ''):
            self.title.set_text('Stable reference   ·   ' + target.path.name)
        else:
            self.title.set_text('Source   ·   ' + self.href)
        self.title.set_tooltip_text(self.href)
        self.open_button.set_sensitive(target is not None and target.kind == KIND_PAGE)
        rich = isinstance(content, Projection)
        illustrated = rich and content.media > 0
        if content == self.projection and not illustrated:
            self.actions()
            return
        # A verified inline commit cannot change image/object tokens. Clipping
        # can still change which ones are visible, so compare the actual list.
        if (local_save and illustrated and self.images and all(self.images)
                and isinstance(self.projection, Projection)
                and [p for p in content.parts if isinstance(p, Media)] ==
                    [p for p in self.projection.parts if isinstance(p, Media)]):
            self.projection = content
            self.actions()
            self.redraw_media()
            return
        self._cancel()
        self.projection = content
        self.actions()
        self.gap = MEDIA_GAP if illustrated else GAP
        if illustrated and content.media == 1 and any(isinstance(p, Media) and p.equation for p in content.parts):
            self.gap = EQUATION_GAP
        if not illustrated:
            if isinstance(self.body, IllustratedText):
                self.scroll.get_child().destroy()
                self._label()
                self.scroll.show_all()
            if rich:
                self.body.set_markup(''.join(content.parts))
            else:
                self.body.set_text(content)
        else:
            if isinstance(self.body, Gtk.Label):
                self.body.set_text('Loading preview…')
            else:
                self.body.set_buffer(Gtk.TextBuffer())

    def load_media(self):
        if self.draft or self.gap == GAP or self.busy or self.images is not None:
            return
        nb = self.view.nb
        items = [p for p in self.projection.parts if isinstance(p, Media)]
        try:
            folder = nb.get_attachments_dir(self.target.path)
            self.busy = True
            self.job = self.view.cache.request(self, nb.folder.path, folder.path, items)
        except Exception:
            log.debug('Could not access attachment directory', exc_info=True)
            self.loaded(())

    def loaded(self, images):
        self.busy = False
        self.job = None
        self.images = images
        if not isinstance(self.body, IllustratedText):
            self.scroll.get_child().destroy()
            self.body = IllustratedText()
            self.scroll.add(self.body)
            self.scroll.show_all()
        self.redraw_media()

    def redraw_media(self):
        if self.images is not None and self.position:
            self.body.render(self.projection, self.images, max(64, self.position[2] - 58))

    def suspend(self):
        if self.busy or self.images is not None:
            self._cancel()
            if isinstance(self.body, IllustratedText):
                self.body.set_buffer(Gtk.TextBuffer())

    def open_source(self, *args):
        session, target = self.view.session, self.target
        if not target or target.kind != KIND_PAGE or not session.root.controller.request_close():
            return
        try:
            session.navigation.open_page(target.path, anchor=target.anchor, anchor_fail_silent=True)
        except TypeError:
            session.navigation.open_page(target.path, anchor=target.anchor)


class InlineView(ConnectorMixin):
    def __init__(self, session):
        self.session = session
        self.pv, self.tv = session.host, session.host.textview
        self.nb = session.notebook
        self.buf = self.tag = self.timer = self.layout_id = None
        self.marker_tag = None
        self.cards = {}
        self.cache = session.root.inline.cache if session.parent else Thumbnails()
        self.media_tags = {}
        self.batch = {}
        self.dirty = set()
        self.reader = None
        self.pending = {}
        self.reload = False
        self.closed = False
        self.connectto(self.tv, 'notify::editable', self.actions)
        self.connectto(session.plugin.preferences, 'changed', self.actions)
        self.connectto(self.tv, 'notify::buffer', self._bind)
        self.connectto(self.tv, 'size-allocate', self._schedule_layout)
        self.connectto(self.tv, 'map', self._schedule_layout)
        self.connectto(self.tv.get_vadjustment(), 'changed', self._schedule_layout)
        self.connectto(self.tv.get_vadjustment(), 'value-changed', self._schedule_layout)
        self.connectto(self.nb, 'stored-page', self._stored)
        self.connectto(self.nb, 'moved-page', self.refresh)
        self.connectto(self.nb, 'deleted-page', self.refresh)
        self._bind()

    def actions(self, *args):
        if self.closed or not self.pv.page:
            return
        for card in self.cards.values():
            card.actions()
            if card.draft:
                card.draft.save_button.set_sensitive(allowed(self) and not card.draft.conflict)

    def change_gap(self, card, height):
        card.gap = height
        n = card.line()
        if self.buf is not None and 0 <= n < self.buf.get_line_count():
            self._media_gap(n, height)
        self._schedule_layout()

    def _bind(self, *args):
        self._clear()
        buf = self.tv.get_buffer()
        if hasattr(buf, 'get_link_tag'):
            self.buf = buf
            self.connectto(buf, 'changed', self._text_changed)
            self.connectto(buf, 'apply-tag', self._tag_changed)
            self.connectto(buf, 'remove-tag', self._tag_changed)
            self.refresh()

    def _clear(self):
        self._stop_reader()
        for sid in (self.timer, self.layout_id):
            if sid:
                GLib.source_remove(sid)
        self.timer = self.layout_id = None
        if self.buf is not None:
            self.disconnect_from(self.buf)
            for card in self.cards.values():
                card.destroy()
            self.cards.clear()
            for tag in (self.tag, self.marker_tag, *self.media_tags.values()):
                if tag:
                    self.buf.get_tag_table().remove(tag)
        self.dirty.clear()
        self.media_tags = {}
        self.buf = self.tag = self.marker_tag = None

    def close(self):
        self.closed = True
        self._clear()
        self.disconnect_all()

    def _tag_changed(self, buf, tag, *args):
        if tag.props.invisible_set:
            self._schedule_layout()
        elif getattr(tag, 'zim_tag', '') in ('link', 'pre', 'code', 'h'):
            self._changed()

    def _stored(self, nb, page):
        if any(c.target is None or not c.target.path or c.target.path.name == page.name
               for c in self.cards.values()):
            self.invalidate(page.name)

    def invalidate(self, name):
        self.batch.pop(name, None)
        self.dirty.add(name)
        self._changed()

    def apply_saved(self, saved):
        """Use the verified index on this GTK turn only. Other views keep their
        normal stored-page notifications. Never interrupt unrelated readers."""
        name = saved.key[0]
        self.batch.pop(name, None)
        if self.closed or self.buf is None:
            return
        try:
            projections = {}
            unresolved = False
            for n, card in tuple(self.cards.items()):
                t = card.target
                if not t or not t.path:
                    unresolved = True
                    continue
                if t.path.name != name:
                    continue
                if t.kind != KIND_PAGE:
                    unresolved = True
                    continue
                if t.anchor not in projections:
                    projections[t.anchor] = project(t, saved.index)
                content = projections[t.anchor]
                if content == card.projection and not card.draft:
                    card.actions()
                    continue
                before = card.gap
                card.update(t, content, local_save=True)
                if before != card.gap and card.line() >= 0:
                    self._media_gap(card.line(), card.gap)
            if not unresolved:
                self.dirty.discard(name)
            self._schedule_layout()
        except Exception:
            # The disk commit succeeded. A display error must never imply retry.
            log.exception('Could not update saved excerpt immediately')
            self.invalidate(name)

    def refresh(self, *args):
        self.reload = True
        self._changed()

    def _text_changed(self, *args):
        # Track line breaks and wrapping before the next paint. Discovery
        # of new references is still coalesced, independent of placement.
        self._schedule_layout(urgent=True)
        self._changed()

    def _changed(self, *args):
        if self.closed or self.buf is None:
            return
        # Coalesce typing without indefinitely postponing refresh on a busy page.
        if not self.timer:
            self.timer = GLib.timeout_add(95, self._scan)

    def _scan(self):
        self.timer = None
        b, page = self.buf, self.pv.page
        if self.closed or b is None or page is None:
            return False
        found = {}
        for n, href in references(b):
            found[n] = href
            if len(found) == MAX_CARDS:
                break
        unchanged = (len(found) == len(self.cards) and
                     all(n in self.cards and self.cards[n].href == href and self.cards[n].line() == n
                         for n, href in found.items())
                     and self._spacing_ok(b, found))
        if unchanged and not self.reload and not self.dirty:
            self._schedule_layout()
            return False
        self._stop_reader()
        if not unchanged:
            # Reserve matching marks first so inserting another copy of a
            # link above an open draft cannot steal its editor or undo state.
            old = defaultdict(deque)
            kept = {}
            for card in self.cards.values():
                n = card.line()
                if n not in kept and found.get(n) == card.href:
                    kept[n] = card
                else:
                    old[card.href].append(card)
            self.cards = {n: kept.get(n) or (old[ref].popleft() if old[ref] else Card(self, ref))
                          for n, ref in found.items()}
            for group in old.values():
                for card in group:
                    card.destroy()
            for n, card in self.cards.items():
                card.anchor(b.get_iter_at_line(n))
            for tag in (self.tag, self.marker_tag, *self.media_tags.values()):
                if tag:
                    b.remove_tag(tag, *b.get_bounds())
            if found:
                if self.tag is None:
                    self.tag = b.create_tag(None, pixels_below_lines=GAP)
                for n, card in self.cards.items():
                    a = b.get_iter_at_line(n)
                    z = a.copy()
                    z.forward_to_line_end()
                    b.apply_tag(self.tag, a, z)
                    if WINDOWS_MARKER:
                        if self.marker_tag is None:
                            self.marker_tag = b.create_tag(None, family='Segoe UI Symbol, Segoe UI, sans-serif')
                        end = a.copy()
                        end.forward_char()
                        b.apply_tag(self.marker_tag, a, end)
                    if card.gap > GAP:
                        self._media_gap(n, card.gap)
        for n, card in self.cards.items():
            if (self.reload or not card.target or not card.target.path
                    or card.target.path.name in self.dirty):
                self.pending.setdefault(card.href, []).append((n, card))
                if card.target is None:
                    card.update(None, 'Loading…')
        self.reload = False
        self.dirty.clear()
        self._schedule_layout()
        if self.pending:
            self.reader = GLib.idle_add(self._read, b, page)
        return False

    def _media_gap(self, n, gap):
        if gap != GAP and gap not in self.media_tags:
            self.media_tags[gap] = self.buf.create_tag(None, pixels_below_lines=gap)
        a = self.buf.get_iter_at_line(n)
        z = a.copy()
        z.forward_to_line_end()
        for size, tag in self.media_tags.items():
            if size == gap:
                self.buf.apply_tag(tag, a, z)
            elif a.has_tag(tag):
                self.buf.remove_tag(tag, a, z)

    def _spacing_ok(self, buf, found):
        if not self.tag:
            return not found
        it = buf.get_start_iter()
        for line in found:
            if not it.begins_tag(self.tag):
                it.forward_to_tag_toggle(self.tag)
            if not it.starts_line() or it.get_line() != line or not it.begins_tag(self.tag):
                return False
            it.forward_to_tag_toggle(self.tag)
            if it.get_line() != line or not it.ends_line() or not it.ends_tag(self.tag):
                return False
        return not it.forward_to_tag_toggle(self.tag)

    def _stop_reader(self):
        self.batch.clear()
        if self.reader:
            GLib.source_remove(self.reader)
        self.reader = None
        if self.pending:
            self.reload = True
            self.pending.clear()

    def _read(self, buf, page):
        # Resolve one distinct source per main-loop turn. GTK and the live
        # Zim page cache must stay on the main thread.
        if self.closed or self.buf is not buf or self.pv.page is not page:
            self.reader = None
            self.pending.clear()
            return False
        href = next(iter(self.pending))
        cards = self.pending.pop(href)
        try:
            target = resolve_target(self.nb, page, href)
            text = excerpt(target, page, self.batch)
        except Exception:
            log.exception('Could not render a linked excerpt')
            target, text = None, 'Could not read the source. Try refreshing the excerpt.'
        for n, card in cards:
            before = card.gap
            card.update(target, text)
            if before != card.gap and card.line() >= 0:
                self._media_gap(card.line(), card.gap)
        self._schedule_layout()
        if self.pending:
            return True
        self.reader = None
        self.batch.clear()
        return False

    def _schedule_layout(self, *args, urgent=False):
        if self.closed or not self.cards:
            return
        if urgent and self.layout_id:
            GLib.source_remove(self.layout_id)
            self.layout_id = None
        if not self.layout_id:
            priority = GLib.PRIORITY_HIGH_IDLE if urgent else GLib.PRIORITY_DEFAULT_IDLE
            self.layout_id = GLib.idle_add(self._layout, priority=priority)

    def _layout(self):
        self.layout_id = None
        if self.closed or not self.tv.get_mapped():
            return False
        visible = self.tv.get_visible_rect()
        width = visible.width
        x = self.tv.get_left_margin() + 10
        w = min(830, width - x - self.tv.get_right_margin() - 18)
        for card in self.cards.values():
            n = card.line()
            if n < 0 or n >= self.buf.get_line_count() or w < 160:
                card.hide()
                card.suspend()
                continue
            it = self.buf.get_iter_at_line(n)
            if any(tag.props.invisible for tag in it.get_tags()) or not it.has_tag(self.tag):
                card.hide()
                card.suspend()
                continue
            top, height = self.tv.get_line_yrange(it)
            if height <= card.gap:
                card.hide()
                card.suspend()
                continue
            # For a TEXT child GTK applies the scroll offset during allocation.
            # Give it the logical position. Only the allocation check below
            # uses window coordinates, or a relayout subtracts scroll twice.
            y = top + height - card.gap + 5
            xx, yy = self.tv.buffer_to_window_coords(TEXT, x, y)
            actual = card.get_allocation()
            drift = card.get_mapped() and (abs(actual.y - yy) > 1 or abs(actual.x - xx) > 1)
            if drift or card.position != (x, top + height, w, card.gap):
                resized = not card.position or card.position[2] != w
                card.position = (x, top + height, w, card.gap)
                card.set_size_request(w, card.gap - 12)
                if resized:
                    card.redraw_media()
                if card.get_parent() is None:
                    card.show()  # GTK sizes a hidden child to 1x1 on initial allocation.
                    self.tv.add_child_in_window(card, TEXT, x, y)
                else:
                    self.tv.move_child(card, x, y)
            card.show()
            if card.gap > GAP and not card.draft:
                if top + height < visible.y - 180 or top > visible.y + visible.height + 180:
                    card.suspend()
                else:
                    card.load_media()
        return False
