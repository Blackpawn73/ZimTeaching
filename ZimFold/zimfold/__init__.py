# SPDX-License-Identifier: GPL-2.0-or-later
"""ZimFold, native heading and list folds for Zim Desktop Wiki."""
import builtins
from weakref import WeakSet
from gi.repository import Gtk, Gdk, GLib
from zim.actions import action
from zim.signals import ConnectorMixin
from zim.plugins import PluginClass
from zim.gui.pageview import PageViewExtension
from .model import Model
from .branch import marker
from .breadcrumbs import Breadcrumbs
from zim.gui.widgets import strip_boolean_result
from .icons import arrow

__version__ = '0.6.0'
_ = getattr(builtins, '_', None) or (lambda text: text)
WIDTH = 24
BRANCH_ACTIONS = {
    'zimfold_move_up': 'up', 'zimfold_move_down': 'down',
    'zimfold_indent': 'indent', 'zimfold_outdent': 'outdent',
    'zimfold_renumber': 'renumber',
}


class ZimFoldPlugin(PluginClass):
    plugin_info = {
        'name': _('ZimFold'),
        'description': _('Move and indent branches from Edit. Ordered lists renumber automatically. See View for folding commands. '
                         'Ctrl+click an arrow to zoom. Supports HoverEdit 0.6 popups. Remembers folds locally across sessions. Version %s.') % __version__,
        'author': 'ZimFold contributors',
    }

    plugin_preferences = (
        ('move_lists', 'bool', _('Use Ctrl+Up and Ctrl+Down to move list branches'), True),
        ('ctrl_arrows', 'bool', _('Use Ctrl+Right and Ctrl+Left for branch zoom'), True),
        ('remember', 'bool', _('Remember folds across page changes and restarts'), True),
    )

    def __init__(self):
        PluginClass.__init__(self)
        self.models = {}

    def attach_popup(self, pageview):
        """Install local controls only. Never register the popup as a Zim window."""
        return PopupFolds(self, pageview)


class FoldSurface:
    """Common folding widgets and buffer ownership for native and embedded views."""

    def _setup_surface(self, pageview):
        self.tv = tv = pageview.textview
        self.editor_view = pageview
        self.model = None
        self.crumbs = Breadcrumbs(self, pageview)
        self.handled_press = False
        self.sync_origin = False
        self.pool = []
        self.pending = None
        # A text border would shift Zim's native checkbox and link hit
        # testing by its width. Reserve a sibling beside the scroller.
        scroll = tv.get_ancestor(Gtk.ScrolledWindow) or getattr(pageview, 'swindow', None)
        box = scroll.get_parent() if scroll is not None else None
        self.margin_widget = None
        self.rail = Gtk.Layout()
        self.rail.set_size(WIDTH, 1)
        self.rail.set_size_request(WIDTH, -1)
        if isinstance(box, Gtk.Box) and box.get_orientation() == Gtk.Orientation.HORIZONTAL:
            index = box.get_children().index(scroll)
            box.pack_start(self.rail, False, False, 0)
            box.reorder_child(self.rail, index)
        elif isinstance(getattr(pageview, 'overlay', None), Gtk.Overlay):
            self.margin_widget = pageview.overlay.get_child()
            self.old_margin = self.margin_widget.get_margin_start()
            self.margin_widget.set_margin_start(self.old_margin + WIDTH)
            self.rail.set_halign(Gtk.Align.START)
            pageview.overlay.add_overlay(self.rail)
        else:
            # Unknown UI layout. Keep the menu and shortcuts available.
            self.rail.destroy()
            self.rail = None
        if self.rail is not None:
            self.rail.show()
            self.connectto(self.rail, 'map', self.queue_layout)
        style = Gtk.CssProvider()
        style.load_from_data(b'''
            button.zimfold-arrow {padding: 0; border: 0; margin: 0; min-width: 20px;
                min-height: 18px; box-shadow: none; background: none;
                border-radius: 4px; font-size: 15px;}
            button.zimfold-arrow:hover {background-color: alpha(currentColor,0.12);}
            button.zimfold-arrow:active {background-color: alpha(currentColor,0.20);}

        ''')
        self.style = style
        self.connectto(pageview, 'destroy', self._destroy_view)
        self.connectto(tv, 'notify::buffer', self._attach)
        self.connectto(tv, 'size-allocate', self.queue_layout)
        self.connectto(tv, 'map', self.queue_layout)
        self.connectto(tv, 'show', self.queue_layout)
        self.connectto(tv, 'key-press-event', self._key)
        self.connectto(tv, 'button-press-event', self._press_text)
        self.connectto(tv, 'button-release-event', self._release_text)
        # Keep the Python wrapper alive. ConnectorMixin uses weak references,
        # while the reused GtkAdjustment retains callbacks on the C side.
        self.adjustment = tv.get_vadjustment()
        self.connectto(self.adjustment, 'value-changed', self.queue_layout)
        self.connectto(self.adjustment, 'changed', self.queue_layout)
        self._attach()

    def _release(self):
        if self.model:
            m, self.model = self.model, None
            m.views.discard(self)
            if not m.views:
                self.plugin.models.pop(m.buf, None)
                m.close()

    def _attach(self, *args):
        if self.dead:
            return
        self._release()
        self.crumbs.clear()
        for button in self.pool:
            button.hide()
        b = self.tv.get_buffer()
        if not hasattr(b, 'get_insert_iter'):
            return
        if b not in self.plugin.models:
            self.plugin.models[b] = Model(b, self.plugin.preferences)
        self.model = self.plugin.models[b]
        self.model.views.add(self)
        self.sync_objects = True
        self.queue_layout()

    def _press_text(self, tv, event):
        self.handled_press = False
        if (event.button != 1 or not self.model or event.type != Gdk.EventType.BUTTON_PRESS
                or event.window != tv.get_window(Gtk.TextWindowType.TEXT)):
            return False
        x, y = tv.window_to_buffer_coords(Gtk.TextWindowType.TEXT, int(event.x), int(event.y))
        m = self.model
        modifiers = event.state & Gtk.accelerator_get_default_mod_mask()
        if not modifiers and m.zoom.root:
            # GTK maps empty space beneath the last visible row to the
            # hidden end of the document. Keep the click inside the branch.
            m.sync()
            last = m.zoom.last_visible()
            if last is not None:
                top, height = tv.get_line_yrange(last)
                if y >= top + height:
                    self.handled_press = True
                    tv.grab_focus()
                    m.buf.place_cursor(last)
                    return True
        if modifiers != Gdk.ModifierType.CONTROL_MASK:
            return False
        m.sync()
        it = strip_boolean_result(tv.get_iter_at_location(x, y))
        if not it or m.buf.get_link_data(it) or it.get_pixbuf() or it.get_child_anchor():
            return False
        line = it.get_line()
        if not any(s.line == line for s in m.shown):
            return False
        if it.get_line_offset() < 2 and m.buf.get_iter_at_line(line).get_pixbuf():
            return False
        r = tv.get_iter_location(it)
        if x > r.x + max(r.width, 12) or y > r.y + r.height:
            return False
        self.handled_press = True
        tv.grab_focus()
        m.zoom.focus(line)
        return True

    def _release_text(self, tv, event):
        if event.button == 1 and self.handled_press:
            self.handled_press = False
            return True
        return False

    def _branch_action(self, op):
        if (self.dead or not self.model or not self.tv.get_editable()
                or getattr(self.editor_view, 'readonly', False)):
            return
        if not self.model.editor.apply(self, op):
            self.tv.error_bell()

    def _list_keys(self, tv, event):
        if (self.dead or not self.model or not self.plugin.preferences['move_lists']
                or not tv.get_editable() or tv.get_buffer().get_has_selection()
                or event.keyval not in (Gdk.KEY_Up, Gdk.KEY_Down, Gdk.KEY_KP_Up, Gdk.KEY_KP_Down)
                or event.state & Gtk.accelerator_get_default_mod_mask() != Gdk.ModifierType.CONTROL_MASK):
            return False
        b = tv.get_buffer()
        tag = marker(b, b.get_insert_iter().get_line())
        if not tag or tag[0] != 'li':
            return False
        self._branch_action('up' if event.keyval in (Gdk.KEY_Up, Gdk.KEY_KP_Up) else 'down')
        return True

    def _key(self, tv, event):
        if self._list_keys(tv, event):
            return True
        if (self.model and event.keyval in (Gdk.KEY_Home, Gdk.KEY_KP_Home)
                and event.state & Gtk.accelerator_get_default_mod_mask() == Gdk.ModifierType.CONTROL_MASK):
            self.model.zoom.exit(source='Ctrl+Home')
            return True
        if (self.model and self.plugin.preferences['ctrl_arrows']
                and event.keyval in (Gdk.KEY_Left, Gdk.KEY_Right, Gdk.KEY_KP_Left, Gdk.KEY_KP_Right)
                and event.state & Gtk.accelerator_get_default_mod_mask() == Gdk.ModifierType.CONTROL_MASK):
            if self.model.zoom.arrow(event.keyval in (Gdk.KEY_Right, Gdk.KEY_KP_Right)):
                return True
        if (self.model and self.model.zoom.root
                and event.keyval in (Gdk.KEY_Down, Gdk.KEY_KP_Down, Gdk.KEY_Right, Gdk.KEY_KP_Right)
                and not (event.state & Gtk.accelerator_get_default_mod_mask())
                and not self.model.buf.get_has_selection()):
            # A normal arrow at the bottom of the view must not land
            # beyond the hidden suffix. Keep navigation through wrapped rows.
            self.model.sync()
            last = self.model.zoom.last_visible()
            point = self.model.buf.get_insert_iter()
            if last is not None and point.get_line() == last.get_line():
                if point.equal(last):
                    return True
                if (event.keyval in (Gdk.KEY_Down, Gdk.KEY_KP_Down)
                        and tv.get_iter_location(point).y == tv.get_iter_location(last).y):
                    self.model.buf.place_cursor(last)
                    return True
        if self.model and isinstance(self, PopupFolds):
            # HoverEdit 0.6 forwards unassigned editor keys to the focused
            # text view. Use the same live accelerator map as the main window.
            mask = Gtk.accelerator_get_default_mod_mask()
            for name in ('zimfold_zoom', 'zimfold_up', 'zimfold_full', 'zimfold_show_once', *BRANCH_ACTIONS):
                found, binding = Gtk.AccelMap.lookup_entry('<Actions>/ZimFoldPageViewExtension/' + name)
                if (found and binding.accel_key and Gdk.keyval_to_lower(event.keyval) == binding.accel_key
                        and event.state & mask == binding.accel_mods & mask):
                    self.invoke(name)
                    return True
        if self.model and event.keyval in (Gdk.KEY_BackSpace, Gdk.KEY_Delete, Gdk.KEY_KP_Delete):
            return self.model.guard_key(event.keyval == Gdk.KEY_BackSpace)
        return False

    def queue_layout(self, *args):
        if not self.pending and not self.dead:
            self.pending = GLib.idle_add(self._layout)

    def _button(self, index):
        if index == len(self.pool):
            btn = Gtk.Button()
            btn.icon = Gtk.Image.new_from_pixbuf(arrow(False))
            btn.add(btn.icon)
            btn.set_can_focus(False)
            btn.set_focus_on_click(False)
            btn.set_no_show_all(True)
            btn.set_relief(Gtk.ReliefStyle.NONE)
            btn.set_size_request(WIDTH - 2, 18)
            btn.get_style_context().add_class('zimfold-arrow')
            btn.get_style_context().add_provider(self.style, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
            btn.connect('clicked', self._click)
            btn.get_child().show()
            self.rail.put(btn, 1, 0)
            btn.fold_key = None
            self.pool.append(btn)
        return self.pool[index]

    def _click(self, button):
        if not self.model or self.dead:
            return
        self.model.sync()
        key = button.fold_key
        if key and key[0] in self.model.shown:
            self.tv.grab_focus()
            state = Gtk.get_current_event_state()
            mods = state[-1] if isinstance(state, tuple) else state
            if mods and mods & Gdk.ModifierType.CONTROL_MASK:
                self.model.zoom.focus(key[0].line)
            else:
                self.model.toggle(key[0].line)

    def _layout(self):
        self.pending = None
        if self.dead or not self.model or not self.tv.get_mapped():
            return False
        tv, m = self.tv, self.model
        self.crumbs.update(m)
        if self.rail is not None and not self.rail.get_visible():
            self.rail.show()
        box = tv.get_visible_rect()
        if self.sync_origin:
            self.sync_origin = False
            # GTK 3 may keep the old first visible paragraph anchored after
            # earlier lines reappear. On a short page the adjustment is
            # already zero, so setting it to zero again sends no signal.
            # Reconcile the viewport before positioning the fold buttons.
            adj = tv.get_vadjustment()
            if box.y > 0 and adj.get_value() == adj.get_lower() and adj.get_lower() == 0:
                adj.emit('value-changed')
                box = tv.get_visible_rect()
        if self.rail is None:
            return False
        pos = tv.translate_coordinates(self.rail, 0, 0)
        if pos is None:
            return False

        first = tv.get_line_at_y(box.y)[0].get_line()
        last = tv.get_line_at_y(box.y + box.height)[0].get_line()
        used = 0
        for s in m.shown:
            if s == m.zoom.root or s.line < first:
                continue
            if s.line > last:
                break
            it = m.buf.get_iter_at_line(s.line)
            r = tv.get_iter_location(it)
            y = r.y + r.height // 2 - 9
            if y + 18 <= box.y or y >= box.y + box.height:
                continue
            btn = self._button(used)
            used += 1
            folded = s.line in m.marks
            y = pos[1] + tv.buffer_to_window_coords(Gtk.TextWindowType.WIDGET, 0, y)[1]
            key = (s, folded, y)
            if btn.fold_key != key:
                btn.fold_key = key
                btn.icon.set_from_pixbuf(arrow(folded))
                label = (_('Expand %s') if folded else _('Collapse %s')) % s.title
                btn.set_tooltip_text(label + '\nCtrl+click to zoom into this branch')
                accessible = btn.get_accessible()
                if accessible is not None:
                    accessible.set_name(label)
                self.rail.move(btn, 1, y)
            btn.icon.show()
            btn.show()
        for btn in self.pool[used:]:
            btn.hide()
        if self.sync_objects:
            self.sync_objects = False
            if m.painted:
                m.sync_widgets()
        return False

    def _remove_surface(self):
        self.dead = True
        if self.pending:
            GLib.source_remove(self.pending)
            self.pending = None
        self._release()
        self.crumbs.destroy()
        for btn in self.pool:
            btn.destroy()
        self.pool.clear()
        if self.rail is not None:
            self.rail.destroy()
            self.rail = None
        if self.margin_widget is not None:
            self.margin_widget.set_margin_start(self.old_margin)


class PopupFolds(FoldSurface, ConnectorMixin):
    """No main-window UI manager, action group or accelerator registration."""
    def __init__(self, plugin, pageview):
        self.plugin = plugin
        self.dead = False
        self._setup_surface(pageview)

    def invoke(self, name):
        if self.dead or not self.model:
            return
        if name in BRANCH_ACTIONS:
            self._branch_action(BRANCH_ACTIONS[name])
            return
        operation = {
            'zimfold_zoom': self.model.zoom.focus,
            'zimfold_up': self.model.zoom.up,
            'zimfold_full': self.model.zoom.exit,
            'zimfold_show_once': self.model.zoom.show_all,
            'zimfold_toggle': self.model.toggle,
            'zimfold_collapse': self.model.collapse_all,
            'zimfold_expand': self.model.expand_all,
            'zimfold_lists': self.model.collapse_lists,
        }.get(name)
        if operation:
            operation()

    def _destroy_view(self, *args):
        self.destroy()

    def destroy(self):
        if not self.dead:
            self.disconnect_all()
            self._remove_surface()


class ZimFoldPageViewExtension(FoldSurface, PageViewExtension):
    def __init__(self, plugin, pageview):
        # Zim 0.77 can retain destroyed secondary editors in its weak list.
        # They have no window or action group and cannot host an extension.
        self.dead = not hasattr(pageview.get_toplevel(), 'add_sidepane_widget')
        if self.dead:
            self.plugin = plugin
            return
        PageViewExtension.__init__(self, plugin, pageview)
        self._home_controls = WeakSet()
        self.connectto(self._window, 'key-press-event', self._before_accelerator)
        self._setup_surface(pageview)
        home = getattr(self._window, 'open_page_home', None)
        if hasattr(home, 'get_gaction'):
            self.connectto(home.get_gaction(), 'activate', self._on_home)
        self._connect_home_controls()

    def _before_accelerator(self, window, event):
        # A native Line Sorter accelerator can fire before the text view.
        if not self.dead and window.get_focus() is self.tv:
            return self._list_keys(self.tv, event)
        return False

    def _connect_home_controls(self):
        # Zim 0.77 wires header/toolbar buttons separately from the menu.
        # The toolbar can be rebuilt after plugin activation.
        home = getattr(self._window, 'open_page_home', None)
        for control in getattr(home, '_proxies', ()):
            if control in self._home_controls:
                continue
            if isinstance(control, (Gtk.ToolButton, Gtk.Button)):
                signal = 'clicked'
            elif isinstance(control, Gtk.Action):
                signal = 'activate'
            else:
                continue
            self.connectto(control, signal, self._on_home)
            self._home_controls.add(control)

    def _layout(self):
        if not self.dead and self.model:
            self._connect_home_controls()
        return super()._layout()

    def _on_home(self, *args):
        # Run after Zim has activated Home, including when it restored
        # a saved cursor position from an earlier visit to this page.
        if (not self.dead and self.model
                and self._window.page == self._window.notebook.get_home_page()
                and self.tv.get_buffer() is self.model.buf):
            self.model.zoom.exit(source='Zim Home')
            self.tv.grab_focus()

    def destroy(self):
        if self.dead:
            self.plugin.extensions.discard(self)
        else:
            PageViewExtension.destroy(self)

    def _destroy_view(self, *args):
        # The widget is being destroyed. Release our own state without
        # removing actions from an already disposed UI manager.
        self.teardown()
        self.disconnect_all()
        self.plugin.extensions.discard(self)
        if self in self.obj.__zim_extension_objects__:
            self.obj.__zim_extension_objects__.remove(self)

    @action(_('Move Branch Up'), accelerator='<Alt><Shift>Up', menuhints='edit')
    def zimfold_move_up(self):
        self._branch_action('up')

    @action(_('Move Branch Down'), accelerator='<Alt><Shift>Down', menuhints='edit')
    def zimfold_move_down(self):
        self._branch_action('down')

    @action(_('Indent Branch'), accelerator='<Alt><Shift>Right', menuhints='edit')
    def zimfold_indent(self):
        self._branch_action('indent')

    @action(_('Outdent Branch'), accelerator='<Alt><Shift>Left', menuhints='edit')
    def zimfold_outdent(self):
        self._branch_action('outdent')

    @action(_('Renumber Current List'), menuhints='edit')
    def zimfold_renumber(self):
        self._branch_action('renumber')

    @action(_('Toggle Section Fold'), accelerator='<Primary><Shift>space', menuhints='view')
    def zimfold_toggle(self):
        if self.model:
            self.model.toggle()

    @action(_('Collapse All Sections'), accelerator='<Primary><Shift>F7', menuhints='view')
    def zimfold_collapse(self):
        if self.model:
            self.model.collapse_all()

    @action(_('Collapse List Branches'), menuhints='view')
    def zimfold_lists(self):
        if self.model:
            self.model.collapse_lists()

    @action(_('Expand All Sections'), accelerator='<Primary><Shift>F8', menuhints='view')
    def zimfold_expand(self):
        if self.model:
            self.model.expand_all()

    @action(_('Zoom into Branch'), accelerator='<Primary><Shift>F9', menuhints='view')
    def zimfold_zoom(self):
        if self.model:
            self.model.zoom.focus()

    @action(_('Up One Branch'), accelerator='<Primary><Shift>F10', menuhints='view')
    def zimfold_up(self):
        if self.model:
            self.model.zoom.up()

    @action(_('Return to Full Page'), accelerator='<Primary><Shift>F11', menuhints='view')
    def zimfold_full(self):
        if self.model:
            self.model.zoom.exit()

    @action(_('Show Entire Page Once'), accelerator='<Primary><Alt>Home', menuhints='view')
    def zimfold_show_once(self):
        if self.model:
            self.model.zoom.show_all()

    def _view_status(self):
        # Collect only layout state. Never read titles, paths or note text.
        import sys
        import zim
        gtk = '.'.join(str(n) for n in (Gtk.get_major_version(), Gtk.get_minor_version(),
                                       Gtk.get_micro_version()))
        lines = ['ZimFold %s    Zim %s    GTK %s    %s' %
                 (__version__, getattr(zim, '__version__', '?'), gtk, sys.platform)]
        for model in list(self.plugin.models.values()):
            for v in list(model.views):
                if v.dead or not v.tv.get_mapped() or v.tv.get_buffer() is not model.buf:
                    continue
                if v is self:
                    name = 'Main editor'
                elif isinstance(v, PopupFolds):
                    name = 'Popup'
                else:
                    name = 'Other editor'
                b = model.buf
                start = b.get_start_iter()
                top = v.tv.get_visible_rect().y
                first = v.tv.get_line_at_y(top)[0].get_line() + 1
                root = model.zoom.root
                lines.extend(['', name + '  ·  Last return: ' + model.zoom.last_return,
                    'Zoom: %s    Breadcrumb: %s    Folds: %d' %
                    ('line %d' % (root.line + 1) if root else 'off',
                     'on' if v.crumbs.bar.get_mapped() else 'off', len(model.marks)),
                    'Top line: %d    Cursor: %d    Total lines: %d' %
                    (first, b.get_insert_iter().get_line() + 1, b.get_line_count()),
                    'First line: %d px    Hidden by ZimFold: %s    Scroll: %d px' %
                    (v.tv.get_line_yrange(start)[1], 'yes' if start.has_tag(model.tag) else 'no', top)])
        return '\n'.join(lines)

    @action(_('ZimFold View Status'), menuhints='view')
    def zimfold_status(self):
        info = self._view_status()
        dialog = Gtk.MessageDialog(transient_for=self._window, modal=True,
                                   message_type=Gtk.MessageType.INFO,
                                   buttons=Gtk.ButtonsType.CLOSE, text=_('ZimFold View Status'))
        dialog.format_secondary_text(info)
        for label in dialog.get_message_area().get_children():
            if isinstance(label, Gtk.Label):
                label.set_selectable(True)
        dialog.connect('response', lambda d, response: d.destroy())
        dialog.show_all()

    def teardown(self):
        self._remove_surface()
