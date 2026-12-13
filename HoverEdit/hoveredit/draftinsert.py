# SPDX-License-Identifier: GPL-2.0-or-later
"""Bind Zim dialogs to the linked page and the private draft buffer."""
import logging
from pathlib import Path
import tempfile
from gi.repository import Gtk, Gdk
from zim.plugins import PluginManager
from .attachments import read_image, thumbnail
from .revision import Refused, allowed

log = logging.getLogger('zim.plugins.hoveredit')


class DraftInsert:
    @property
    def textview(self):
        return self.tv

    def get_toplevel(self):
        return self.tv.get_toplevel()

    def scroll_cursor_on_screen(self):
        self.tv.scroll_mark_onscreen(self.buf.get_insert())

    @property
    def readonly(self):
        return not self.ready()

    def ready(self):
        return (not self.finished and not self.working and not self.conflict
                and self.card.draft is self and allowed(self.view)
                and self.view.pv.page.name == self.host_name
                and self.page is self.card.target.page and not self.page.readonly)

    def insert_menu(self):
        btn = Gtk.MenuButton()
        btn.set_label('Insert')
        btn.set_relief(Gtk.ReliefStyle.NONE)
        btn.set_can_focus(False)
        menu = Gtk.Menu()
        for title, action in [('Link…     Ctrl+L', 'link'), ('Page or heading…     Ctrl+Shift+H', 'heading'),
                              ('Equation…     Ctrl+E', 'equation'), ('Image…', 'image'),
                              ('Paste image', 'clipboard')]:
            item = Gtk.MenuItem.new_with_label(title)
            item.connect('activate', lambda _, key=action: self.invoke(key))
            menu.append(item)
        menu.show_all()
        btn.set_popup(menu)
        return btn

    def invoke(self, action):
        if not self.ready() or self.in_dialog:
            return
        owner = self.view.session.parent or self.view.session
        if owner._inserting:
            return
        self.in_dialog = owner._inserting = True
        try:
            self.tv.grab_focus()
            if action == 'link':
                from zim.gui.pageview.dialogs import InsertLinkDialog
                draft = self
                class BoundLinkDialog(InsertLinkDialog):
                    def do_response_ok(dialog):
                        if not draft.ready():
                            return True
                        return super().do_response_ok()
                BoundLinkDialog(self.tv, self).run()
            elif action == 'heading':
                from .picker import choose_link
                choose_link(self, self.ready, allow_inline=False)
            elif action == 'image':
                self.choose_image()
            elif action == 'clipboard':
                self.paste_image()
            elif action == 'equation':
                self.equation()
        except Refused as exc:
            if not self.finished:
                self.notice(str(exc))
        except Exception as exc:
            log.exception('Could not insert %s in draft', action)
            if not self.finished:
                self.notice('Insert failed. ' + str(exc))
        finally:
            self.in_dialog = owner._inserting = False
            if self.ready():
                self.tv.grab_focus()
                self.scroll_cursor_on_screen()

    def choose_image(self):
        dialog = Gtk.FileChooserDialog(title='Insert image into ' + self.page.name,
            transient_for=self.get_toplevel(), modal=True, destroy_with_parent=True,
            action=Gtk.FileChooserAction.OPEN)
        dialog.add_buttons('_Cancel', Gtk.ResponseType.CANCEL, '_Insert', Gtk.ResponseType.OK)
        filt = Gtk.FileFilter()
        filt.set_name('Images (PNG, JPEG, BMP, GIF)')
        for ext in ('png', 'jpg', 'jpeg', 'gif', 'bmp'):
            filt.add_pattern('*.' + ext)
            filt.add_pattern('*.' + ext.upper())
        dialog.add_filter(filt)
        try:
            if dialog.run() == Gtk.ResponseType.OK and self.ready():
                self.add_picture(read_image(dialog.get_filename()))
        finally:
            dialog.destroy()

    def paste_image(self):
        def receive(clipboard, pix):
            if not self.ready() or not self.tv.has_focus():
                return
            try:
                if pix is None:
                    raise Refused('No image on the clipboard.')
                self.add_picture(pix)
            except Exception as exc:
                self.notice(str(exc))
        self.tv.get_clipboard(Gdk.SELECTION_CLIPBOARD).request_image(receive)

    def add_picture(self, pix, tex=None, replacement=None, fingerprint=None):
        if not self.ready():
            return
        original = None
        attrs = {'type': 'equation'} if tex is not None else {}
        if replacement is not None:
            pos, old = replacement
            attrs = dict(old)
            original = attrs.pop('src')
            if self.buf.get_image_data(self.buf.get_iter_at_offset(pos)) != old:
                raise Refused('The equation moved. Select it again.')
        src = self.files.add(pix, tex, original, fingerprint)
        if not self.raw:
            self.buf.pictures[src] = thumbnail(pix, tex)
        with self.buf.user_action:
            if replacement is not None:
                a = self.buf.get_iter_at_offset(pos)
                b = a.copy()
                b.forward_char()
                self.buf.delete(a,b)
                self.buf.place_cursor(a)
            else:
                self.buf.delete_selection(True, True)
            if self.raw:
                self.buf.insert_at_cursor('{{' + src + ('?type=equation' if tex is not None else '') + '}}')
            else:
                self.buf.insert_image_at_cursor(None, src, **attrs)
        self.scroll_cursor_on_screen()
        self.notice('Staged for ' + self.page.name + '. Save to write the attachment.')

    def equation_at_cursor(self):
        if self.raw:
            return None
        bounds = self.buf.get_selection_bounds()
        if bounds:
            if bounds[1].get_offset() - bounds[0].get_offset() != 1:
                return None
            positions = [bounds[0]]
        else:
            it = self.buf.get_insert_iter()
            before = it.copy()
            positions = [it]
            if before.backward_char():
                positions.append(before)
        for it in positions:
            info = self.buf.get_image_data(it)
            if info and info.get('type') == 'equation':
                return it.get_offset(), info
        return None

    def equation(self):
        from zim.newfs import LocalFile
        from zim.plugins.base.imagegenerator import ImageGeneratorDialog
        obj = PluginManager.insertedobjects.get('image+equation')
        if not obj:
            raise Refused('Enable Insert Equation in Zim and install latex and dvipng.')
        replacement = self.equation_at_cursor()
        stamp = None
        code, data = '', None
        if replacement:
            src = replacement[1]['src']
            if src in self.files.items:
                data, code, _, stamp = self.files.items[src]
            else:
                data, code, stamp = self.files.equation_source(self.notebook, self.page, src)
        gen = obj.generator_klass(obj.plugin, self.notebook, self.page)
        try:
            with tempfile.TemporaryDirectory(prefix='hoveredit-eq-') as tmp:
                image = None
                if data:
                    path = Path(tmp) / 'preview.png'
                    path.write_bytes(data)
                    image = LocalFile(str(path))
                dialog = ImageGeneratorDialog(self.tv, obj.label, gen, image, code, obj.syntax)
                result = dialog.run()
                if not result or result[0] is None or not self.ready():
                    return
                text, rendered = result
                if not rendered or not rendered.exists():
                    raise Refused('Equation could not be rendered. Check the LaTeX log.')
                if text == code:
                    return
                self.add_picture(read_image(rendered.path), text, replacement, stamp)
        finally:
            gen.cleanup()
