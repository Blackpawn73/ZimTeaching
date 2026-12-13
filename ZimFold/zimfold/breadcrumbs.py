# SPDX-License-Identifier: GPL-2.0-or-later
"""Compact branch navigation for a native or embedded Zim page view."""
from gi.repository import Gtk, Pango

class Breadcrumbs:
    def __init__(self, owner, pageview):
        self.owner = owner
        self.key = None
        self.bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=2)
        self.bar.set_no_show_all(True)
        self.bar.get_style_context().add_class('zimfold-path')
        self.css = Gtk.CssProvider()
        self.css.load_from_data(b'''
            .zimfold-path {padding: 3px 4px; background-color: alpha(#1283d6,0.07);
                border-bottom: 1px solid alpha(#1283d6,0.26);}
            .zimfold-path button {min-width: 16px; min-height: 23px; padding: 1px 5px;
                border-radius: 4px; border: 0; box-shadow: none; background: none;}
            .zimfold-path button.whole-page {background: alpha(#1283d6,0.11);}
            .zimfold-path button:hover {background-color: alpha(#1283d6,0.16);}
            .zimfold-path .active-branch {font-weight: bold; padding: 0 4px;}
        ''')
        self._style(self.bar)
        pageview.pack_start(self.bar, False, False, 0)
        pageview.reorder_child(self.bar, 0)

    def _style(self, w):
        w.get_style_context().add_provider(self.css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

    def _label(self, text, limit):
        w = Gtk.Label.new(text)
        w.set_xalign(0)
        w.set_ellipsize(Pango.EllipsizeMode.END)
        w.set_max_width_chars(limit)
        w.set_tooltip_text(text)
        return w

    def _button(self, caption, tip, action, icon=False):
        btn = Gtk.Button()
        btn.set_can_focus(False)
        btn.set_focus_on_click(False)
        btn.set_relief(Gtk.ReliefStyle.NONE)
        btn.add(Gtk.Image.new_from_icon_name(caption, Gtk.IconSize.MENU) if icon else self._label(caption, 18))
        btn.set_tooltip_text(tip)
        btn.connect('clicked', self._go, action)
        self._style(btn)
        self.bar.pack_start(btn, False, False, 0)
        return btn

    def _go(self, widget, action):
        m = self.owner.model
        if not m or self.owner.dead:
            return
        self.owner.tv.grab_focus()
        m.sync()
        if isinstance(action, int):
            m.zoom.move(action)
        elif action == 'full':
            m.zoom.exit()
        elif action == 'up':
            m.zoom.up()
        elif any(s.line == action.line and s.kind == action.kind and s.title == action.title
                 for s in m.zoom.path()):
            m.zoom.ancestor(action)

    def _overflow(self, sections):
        btn = Gtk.MenuButton()
        btn.set_label('…')
        btn.set_can_focus(False)
        btn.set_focus_on_click(False)
        btn.set_tooltip_text('Earlier branches')
        self._style(btn)
        menu = Gtk.Menu()
        for s in sections:
            item = Gtk.MenuItem.new_with_label(s.title[:80])
            item.connect('activate', self._go, s)
            menu.append(item)
        menu.show_all()
        btn.set_popup(menu)
        self.bar.pack_start(btn, False, False, 0)
        self.overflow = btn

    def clear(self):
        self.bar.hide()
        self.key = None
        self.overflow = None
        self.links = {}
        for child in self.bar.get_children():
            child.destroy()

    def update(self, m):
        if not m.zoom.root:
            if self.key is not None:
                self.clear()
            return
        path = m.zoom.path()
        width = self.owner.tv.get_allocated_width()
        # Reserve room for navigation, overflow and the current branch.
        slots = max(0, (width - 302) // 165)
        key = (tuple((s.line,s.title) for s in path), slots, m.zoom.index, len(m.zoom.history))
        if self.key == key:
            return
        self.clear()
        self.key = key
        self.full = self._button('Full page', 'Return to the top of the full page', 'full')
        self.full.get_style_context().add_class('whole-page')
        self.back = self._button('go-previous-symbolic', 'Previous branch', -1, True)
        self.forward = self._button('go-next-symbolic', 'Next branch', 1, True)
        self.back.set_sensitive(m.zoom.index > 0)
        self.forward.set_sensitive(m.zoom.index + 1 < len(m.zoom.history))
        self.up = self._button('go-up-symbolic', 'Up one level', 'up', True)
        ancestors = path[:-1]
        cut = max(0, len(ancestors) - slots)
        if cut:
            self._overflow(ancestors[:cut])
        for s in ancestors[cut:]:
            self.links[s.line] = self._button(s.title, 'Zoom to ' + s.title, s)
            self.bar.pack_start(Gtk.Label.new('›'), False, False, 0)
        self.current = self._label(path[-1].title, 55)
        self.current.get_style_context().add_class('active-branch')
        self._style(self.current)
        self.bar.pack_start(self.current, True, True, 0)
        for child in self.bar.get_children():
            child.show_all()
        self.bar.show()

    def destroy(self):
        self.clear()
        self.bar.destroy()
        self.owner = None
