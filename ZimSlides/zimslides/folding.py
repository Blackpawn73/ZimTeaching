# SPDX-License-Identifier: GPL-2.0-or-later
"""Presentation-only ZimFold views. Never borrow or persist the editor's model."""
from zim.plugins.zimfold import PopupFolds


class SlideFolds(PopupFolds):
    def __init__(self, plugin, surface, update_button, collapsed=False):
        self.provider = plugin
        self.update_button = update_button
        self.collapsed = collapsed
        self.key = None
        self.states = {}
        # PopupFolds needs a model registry and preferences. Isolate both to
        # prevent slide line numbers from loading or overwriting page folds.
        self.models = {}
        self.preferences = dict(remember=False, move_lists=False,
                                ctrl_arrows=plugin.preferences['ctrl_arrows'])
        super().__init__(self, surface)

    def remember(self):
        m = self.model
        if self.key is not None and m:
            root = m.zoom.root
            self.states[self.key] = (set(m.marks), root.line if root else None)

    def restore(self, index, step):
        # A PAUSE constructs a different, longer buffer. Keep independent
        # states per step so a collapsed heading cannot swallow new answers.
        self.key = (index, step)
        m = self.model
        if m is None:
            return
        # An empty saved set is an explicit choice to stay expanded. Apply
        # the initial preference only to the first step, never a new answer.
        if self.collapsed and step == 0 and self.key not in self.states:
            m.collapse_all()
        lines, focus = self.states.get(self.key, (set(), None))
        if lines:
            m._select_folds(lines & {s.line for s in m.items}, persist=False)
        if focus is not None:
            m.zoom.focus(focus)
        self.update_button()

    def _layout(self):
        result = super()._layout()
        if not self.dead:
            self.update_button()
        return result

    def toggle_outline(self, expand):
        m = self.model
        if not m or not m.items:
            return
        if expand:
            if m.zoom.root:
                m.zoom.exit()
            m.expand_all()
        else:
            m.collapse_all()
        self.tv.get_vadjustment().set_value(0)
        self.tv.grab_focus()
        self.update_button()
