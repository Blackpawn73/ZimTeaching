# SPDX-License-Identifier: GPL-2.0-or-later
"""Immutable slide colours. Never change the notebook's own style table."""
from dataclasses import dataclass, replace
from .typography import Typography, settings
from gi.repository import Gdk


@dataclass(frozen=True)
class Theme:
    name: str
    heading: str
    subtitle: str
    text: str
    small_caps: bool
    paper: str = '#ffffff'
    fonts: Typography = Typography()
    collapsed: bool = False

    def ink(self, original, alternate=None):
        """Keep all previous colours when the Classic preset is selected."""
        return original if self.name == 'Classic' else alternate or self.text


GREY = Theme('Grey', '#606060', '#000000', '#000000', True)
CLASSIC = Theme('Classic', '#132e45', '#076f73', '#213c51', False, '#fafbf7')


def color(value, fallback):
    # GTK stores native colour selections as rgb(...) strings. Normalize
    # before passing them to GTK CSS and the Pango text tags.
    rgba = Gdk.RGBA()
    if not value or not rgba.parse(value):
        return fallback
    return '#%02x%02x%02x' % tuple(round(c*255) for c in (rgba.red,rgba.green,rgba.blue))


def resolve(preferences, override='', overrides=()):
    name = override or preferences['scheme']
    if name == 'Custom':
        palette = Theme(name, color(preferences['heading_color'], GREY.heading),
                     color(preferences['subtitle_color'], GREY.subtitle),
                     color(preferences['text_color'], GREY.text),
                     preferences['small_caps'])
    else:
        palette = CLASSIC if name == 'Classic' else GREY
    options = dict(overrides)
    collapsed = options.get('outline', preferences['outline_start']) == 'Collapsed'
    return replace(palette, fonts=settings(preferences,options), collapsed=collapsed)
