# SPDX-License-Identifier: GPL-2.0-or-later
"""One private draft per active card. The host page never owns the draft."""
import hashlib
import json
import logging
import os
from pathlib import Path
import tempfile

from gi.repository import Gdk, Gtk, Pango
from zim.gui.pageview import TextBuffer
from zim.formats.wiki import Parser
from .recovery import recovery_folder
from .draftinsert import DraftInsert
from .attachments import PendingFiles
from .revision import Revision, Refused, allowed, wiki

log = logging.getLogger('zim.plugins.hoveredit')
EDIT_GAP = 310


def _button(text, tip, callback):
    btn = Gtk.Button.new_with_label(text)
    btn.set_relief(Gtk.ReliefStyle.NONE)
    btn.set_can_focus(False)
    btn.set_tooltip_text(tip)
    btn.connect('clicked', lambda *_: callback())
    return btn


def _label(text):
    label = Gtk.Label(label=text, xalign=0)
    label.set_ellipsize(Pango.EllipsizeMode.MIDDLE)
    label.set_width_chars(2)
    return label


class WikiBuffer(TextBuffer):
    def insert_link_at_cursor(self, text, href=None, **attrib):
        href = href or text
        self.insert_at_cursor('[[' + href + ('|' + text if text != href else '') + ']]')


def _plain_buffer(view, page, value):
    b = WikiBuffer(view.nb, page)
    b.set_text(value)
    b.undostack.clear_undostack()
    b.set_modified(False)
    return b


class RichBuffer(TextBuffer):
    """Reuse already decoded thumbnails. Never start a generator from a draft."""
    def __init__(self, card, tree, pictures):
        from .excerpt import Media
        media = [part for part in card.projection.parts if isinstance(part, Media)]
        self.pictures = {item.src: pix for item,pix in zip(media, card.images or ()) if pix}
        self.pictures.update(pictures)
        super().__init__(card.view.nb, card.target.page, parsetree=tree)

    def insert_image_at_cursor(self, file, src, **attrib):
        pix = self.pictures[src].copy()
        pix.zim_type = 'img'
        pix.zim_attrib = dict(attrib, src=src)
        self.insert_pixbuf(self.get_insert_iter(), pix)

    def insert_object_at_cursor(self, attrib, data):
        opts = dict(attrib)
        opts['type'] = opts['type'][len('image+'):]
        self.insert_image_at_cursor(None, **opts)


def make_buffer(card, value, pictures):
    """Use rich editing only when conversion is lossless and has no live objects."""
    tree = Parser().parse(value)
    complex_content = any(k in ('anchor','table','line','pre') or
        (k == 'object' and not str(v.get('type')).startswith('image+')) for k,v in tree.iter_tokens())
    if not complex_content:
        try:
            b = RichBuffer(card, tree, pictures)
            if wiki(b.get_parsetree()) == value:
                return b, False
        except (KeyError, ValueError, AssertionError):
            pass
    return _plain_buffer(card.view, card.target.page, value), True


class Draft(DraftInsert):
    def __init__(self, card, revision):
        self.card = card
        self.view = view = card.view
        self.base = revision
        self.notebook, self.page = view.nb, card.target.page
        self.files = PendingFiles()
        self.in_dialog = False
        pictures = {}
        self.confirm = False
        self.working = False
        self.conflict = False
        self.finished = False
        self.path = None
        self.host_name = view.pv.page.name
        identity = [view.nb.folder.path, self.host_name, card.href]
        self.prefix = 'inline-' + hashlib.sha256(json.dumps(identity).encode()).hexdigest()[:32] + '-'
        value = revision.span.value
        folder = Path(recovery_folder())
        previous = sorted(folder.glob(self.prefix + '*.json'), key=lambda p:p.stat().st_mtime_ns)
        if previous:
            path = previous[-1]
            data = json.loads(path.read_text(encoding='utf-8'))
            if data.get('identity') == identity:
                self.path = path
                self.conflict = (data['sha'] != revision.sha.hex() or data['target'] != list(revision.key))
                value = data['value']
                pictures = self.files.recover(data.get('attachments', {}))
        self.identity = identity
        self.buf, self.raw = make_buffer(card, value, pictures)
        self.initial = self.value()
        self.widget = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self.widget.set_border_width(7)
        bar = Gtk.Box(spacing=3)
        self.widget.pack_start(bar, False, False, 0)
        self.heading = _label('Editing   ·   ' + revision.key[0] + '   /   ' + revision.span.label)
        self.heading.set_tooltip_text(card.href)
        bar.pack_start(self.heading, True, True, 4)
        if not self.raw:
            for title, fmt in [('B','strong'),('I','emphasis')]:
                button = _button(title, 'Bold (Ctrl+B)' if fmt=='strong' else 'Italic (Ctrl+I)',
                                 lambda f=fmt: self.format(f))
                button.get_child().set_markup('<b>B</b>' if fmt=='strong' else '<i>I</i>')
                bar.pack_start(button, False, False, 0)
        self.insert_button = self.insert_menu()
        bar.pack_start(self.insert_button, False, False, 0)
        self.cancel_button = _button('Cancel', 'Cancel the inline edit (Esc)', self.cancel)
        bar.pack_start(self.cancel_button, False, False, 0)
        self.save_button = _button('Save', 'Save the linked source (Ctrl+S)', self.save)
        self.save_button.set_relief(Gtk.ReliefStyle.NORMAL)
        self.save_button.get_style_context().add_class('suggested-action')
        bar.pack_start(self.save_button, False, False, 0)
        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.tv = Gtk.TextView.new_with_buffer(self.buf)
        self.tv.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        self.tv.set_left_margin(10)
        self.tv.set_right_margin(10)
        self.tv.set_top_margin(9)
        self.tv.set_bottom_margin(9)
        self.tv.set_pixels_below_lines(3)
        self.tv.set_monospace(self.raw)
        self.tv.drag_dest_set(Gtk.DestDefaults(0), [], Gdk.DragAction(0))
        self.tv.connect('drag-drop', lambda *_: True)
        self.tv.connect('paste-clipboard', self._paste)
        scroll.add(self.tv)
        self.widget.pack_start(scroll, True, True, 0)
        footer = Gtk.Box(spacing=4)
        self.status = _label('')
        footer.pack_start(self.status, True, True, 4)
        footer.pack_end(_button('Copy', 'Copy this draft as Zim wiki text', self.copy), False, False, 0)
        self.widget.pack_end(footer, False, False, 0)
        self.buf.place_cursor(self.buf.get_start_iter())
        self.handlers = [self.buf.connect(sig, self._changed) for sig in ('changed', 'modified-changed')]
        self.hint()
        if self.path:
            self.notice('Source changed. Copy the recovered text before discarding.' if self.conflict
                        else 'Recovered draft. Review before saving.')
            self.save_button.set_sensitive(not self.conflict)

    def value(self):
        if self.raw:
            return self.buf.get_text(*self.buf.get_bounds(), True)
        return wiki(self.buf.get_parsetree())

    def notice(self, message):
        self.status.set_text(message)
        self.status.set_tooltip_text(message)

    def hint(self):
        mode = 'Wiki text' if self.raw else 'Formatted text'
        self.notice(mode + '   ·   Ctrl+S saves the source   ·   Esc cancels')

    def _changed(self, *args):
        if self.finished:
            return
        self.confirm = False
        self.cancel_button.set_label('Cancel')
        if not self.conflict:
            self.hint()

    def format(self, fmt):
        if not self.raw:
            with self.buf.user_action:
                self.buf.toggle_format_tag_by_name_interactive(fmt)
            self.tv.grab_focus()

    def _paste(self, tv):
        # Text is preferred when both text and an image are advertised.
        tv.stop_emission_by_name('paste-clipboard')
        def ready(clipboard, text, *args):
            if text is None and self.ready() and self.tv.has_focus():
                self.paste_image()
            elif text and self.ready() and self.tv.has_focus():
                with self.buf.user_action:
                    self.buf.delete_selection(True, True)
                    self.buf.insert_at_cursor(text)
        tv.get_clipboard(Gdk.SELECTION_CLIPBOARD).request_text(ready)

    def copy(self):
        value = self.value()
        cb = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
        cb.set_text(value, -1)
        self.notice('Wiki text copied. Staged files stay in the draft.' if self.files.items
                    else 'Draft copied as Zim wiki text.')

    def key(self, event):
        k = Gdk.keyval_to_lower(event.keyval)
        mods = int(event.state)
        ctrl = bool(mods & int(Gdk.ModifierType.CONTROL_MASK))
        shift = bool(mods & int(Gdk.ModifierType.SHIFT_MASK))
        if k == Gdk.KEY_Escape:
            self.cancel()
        elif ctrl and k in (Gdk.KEY_s, Gdk.KEY_Return, Gdk.KEY_KP_Enter):
            self.save()
        elif ctrl and k in (Gdk.KEY_z, Gdk.KEY_y):
            undo = self.buf.undostack
            (undo.redo if shift or k == Gdk.KEY_y else undo.undo)()
            self.tv.scroll_mark_onscreen(self.buf.get_insert())
        elif ctrl and k == Gdk.KEY_l:
            self.invoke('link')
        elif ctrl and shift and k == Gdk.KEY_h:
            self.invoke('heading')
        elif ctrl and k == Gdk.KEY_e:
            self.invoke('equation')
        elif ctrl and k in (Gdk.KEY_b, Gdk.KEY_i):
            self.format('strong' if k == Gdk.KEY_b else 'emphasis')
        elif self.base.span.line and k in (Gdk.KEY_Return,Gdk.KEY_KP_Enter):
            self.notice('A marked paragraph or list item uses one line. Ctrl+S saves.')
        elif ctrl and k not in (Gdk.KEY_a, Gdk.KEY_c, Gdk.KEY_x, Gdk.KEY_v,
                Gdk.KEY_Left, Gdk.KEY_Right, Gdk.KEY_Home, Gdk.KEY_End,
                Gdk.KEY_BackSpace, Gdk.KEY_Delete):
            # Keep unrelated notebook actions away from the focused draft.
            return True
        else:
            return False
        return True

    def save(self):
        if self.finished or self.working or self.conflict:
            return
        self.working = True
        try:
            value = self.value()
            saved = None
            if value != self.base.span.value:
                saved = self.base.commit(self.view, self.card.href, value, files=self.files)
                self.card.last_save = (saved.key, saved.sha, self.base.span.value,
                                       self.base.objects if self.files.used else None)
            self.finish(saved)
        except Refused as exc:
            self.notice(str(exc))
        except Exception:
            log.exception('Could not save an inline draft')
            self.notice('Could not save. Copy this draft before leaving.')
        finally:
            self.working = False

    def cancel(self):
        if self.finished or self.working:
            return
        if not self.confirm and (self.path or self.value() != self.initial):
            self.confirm = True
            self.cancel_button.set_label('Discard')
            self.notice('Unsaved changes. Press Esc again or choose Discard.')
        else:
            self.finish()

    def disconnect(self):
        self.finished = True
        for handler in self.handlers:
            self.buf.disconnect(handler)
        self.handlers = []
        menu = self.insert_button.get_popup()
        if menu is not None:
            menu.destroy()

    def finish(self, saved=None):
        self.disconnect()
        if self.path:
            try:
                self.path.unlink()
            except OSError:
                log.warning('Could not remove recovery file %s', self.path)
        self.card.end_edit(saved)

    def preserve(self):
        """Forced page switch, removal or shutdown. Explicit cancellation never comes here."""
        if self.finished:
            return
        value = self.value()
        if value == self.initial:
            return
        directory = Path(recovery_folder())
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        payload = dict(identity=self.identity, sha=self.base.sha.hex(), target=list(self.base.key), value=value,
                       attachments=self.files.recovery())
        if self.conflict and self.path:
            # Never bless an older recovered revision as current.
            payload['sha'] = ''
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf8', dir=directory,
                prefix=self.prefix, suffix='.tmp', delete=False) as f:
            json.dump(payload, f, ensure_ascii=False)
        final = self.path or Path(f.name).with_suffix('.json')
        os.replace(f.name, final)
        self.path = final
        log.warning('HoverEdit preserved an unfinished draft at %s', final)
