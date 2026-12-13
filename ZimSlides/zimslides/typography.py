# SPDX-License-Identifier: GPL-2.0-or-later
"""Type settings for a 960 × 540 pt reference slide."""
from dataclasses import dataclass
from gi.repository import Gdk


def _installed():
    defaults = ('Sans', 'Serif', 'Monospace')
    try:
        import gi
        gi.require_version('PangoCairo','1.0')
        from gi.repository import PangoCairo
        families = PangoCairo.FontMap.get_default().list_families()
    except Exception:
        # Some Windows builds omit the optional PangoCairo typelib.
        if not Gdk.Display.get_default():
            return defaults
        from gi.repository import Gtk
        label = Gtk.Label()
        families = label.get_pango_context().list_families()
        label.destroy()
    names = {f.get_name() for f in families if f.get_name() and not f.get_name().startswith('@')}
    return defaults + tuple(sorted(names.difference(defaults), key=str.casefold))


FAMILIES = _installed()
_BY_NAME = {name.casefold(): name for name in FAMILIES}


def css_font(family):
    # Quote installed font names, including spaces, for GTK CSS.
    return '"' + family.replace('\\', '\\\\').replace('"', '\\"') + '"'


@dataclass(frozen=True)
class Font:
    family: str = 'Sans'
    size: int = 0

    def pixels(self, factor, automatic):
        return max(8, round(self.size*factor)) if self.size else round(automatic)


@dataclass(frozen=True)
class Typography:
    heading: Font = Font()
    subtitle: Font = Font()
    body: Font = Font()


def settings(prefs, options):
    def font(role):
        family = prefs[role+'_font']
        size = prefs[role+'_size']
        if role in options:
            name, points = options[role]
            family = name or family
            if points is not None:
                size = points
        return Font(_BY_NAME.get(family.casefold(), 'Sans'), size)
    return Typography(font('heading'),font('subtitle'),font('body'))
