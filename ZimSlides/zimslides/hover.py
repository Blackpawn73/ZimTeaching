# SPDX-License-Identifier: GPL-2.0-or-later
"""Optional adapter for HoverEdit 0.9.5. Keep normal notebook sessions untouched."""
from zim.notebook import Path
from zim.gui.pageview.textbuffer import TextBuffer
from zim.plugins.hoveredit.session import HoverSession
from zim.plugins.hoveredit.editor import PageEditor, MODE_READONLY
from .surface import SlideBuffer


class PreviewBuffer(SlideBuffer):
    # Previews need real anchor icons for Zim's find_anchor() and ZimFold.
    insert_anchor_at_cursor = TextBuffer.insert_anchor_at_cursor
    def _create_link_tag(self, *args, **kw):
        if self.theme.name == 'Classic':
            return TextBuffer._create_link_tag(self,*args,**kw)
        return super()._create_link_tag(*args,**kw)


class PreviewPage(Path):
    """No connection to the notebook's save handlers or generator models."""
    readonly = True
    modified = False

    def __init__(self, notebook, page, width, theme):
        super().__init__(page.name)
        self.source_file = page.source_file
        live = page.get_textbuffer()
        tree = live.get_parsetree() if live is not None else page.get_parsetree()
        self.buffer = PreviewBuffer(notebook, page, (tree,), 1.24, width, theme)

    def get_textbuffer(self, constructor=None):
        return self.buffer

    def get_parsetree(self):
        return self.buffer.get_parsetree()


class PreviewEditor(PageEditor):
    def attach(self, page, anchor=None, mode=MODE_READONLY):
        # Even a read-only PageView can instantiate a native equation model
        # and regenerate stale files. Load only display text and saved pixels.
        copy = PreviewPage(self.notebook, page, self.image_width, self.theme)
        ok = super().attach(copy, anchor, MODE_READONLY)
        if hasattr(self.pageview, "_set_overlay_visibility"):
            self.pageview._set_overlay_visibility(False)
        return ok


class TeachingSession(HoverSession):
    def __init__(self, plugin, host, navigation, parent=None):
        super().__init__(plugin, host, navigation, parent)
        self.editor = PreviewEditor(self.notebook, navigation)
        self.editor.theme = navigation.theme
        self.editor.image_width = max(120, self.settings().window_width - 105)

    def _mode_for(self, page):
        return MODE_READONLY

    def _ensure_child(self):
        if self.child is None and self.editor.page is not None and self.depth <= self.settings().max_depth:
            self.child = TeachingSession(self.plugin, self.editor.pageview, self.navigation, parent=self)

    def on_objecttypes_changed(self, *args):
        self._invalidate_bindings()
        self.controller.request_close()

    def remember_size(self, width, height):
        # A projector-specific resize should not change normal editor settings.
        pass
