# SPDX-License-Identifier: GPL-2.0-or-later
"""Small, self-contained toolbar glyphs for minimal GTK distributions."""
from gi.repository import Gtk, GdkPixbuf, GLib

# 16x16 monochrome row masks. Use the widget's foreground in both themes.
_SHAPES = {
    'inline': (0,0,0x3000,0x3000,0x3000,0x3000,0x3060,0x3030,
               0x3018,0x3ffc,0x3ffc,0x18,0x30,0x60,0,0),
    'undo': (0,0,0,0x400,0xc00,0x1800,0x3ff0,0x7ff8,
             0x380c,0x180c,0xc0c,0x40c,0x18,0x30,0,0),
    'open': (0,0,0x1fc,0x1fc,0x1c,0x303c,0x3074,0x30e4,
             0x31c4,0x3380,0x3300,0x300c,0x3ffc,0x3ffc,0,0),
    'refresh': (0,0,0x7c0,0x1ff4,0x383c,0x301c,0x60fc,0x60fc,
                0x6000,0x6006,0x300c,0x381c,0x1ff8,0x7e0,0,0),
    'search': (0,0xf00,0x1f80,0x30c0,0x3060,0x6060,0x6060,0x3060,
               0x30c0,0x1fe0,0xfe0,0x70,0x38,0x1c,0x8,0),
}


def glyph(widget, name):
    color = widget.get_style_context().get_color(Gtk.StateFlags.NORMAL)
    rgb = bytes(round(255 * v) for v in (color.red, color.green, color.blue))
    data = b''.join(rgb + (b'\xff' if row & (1 << bit) else b'\x00')
                    for row in _SHAPES[name] for bit in range(15, -1, -1))
    return GdkPixbuf.Pixbuf.new_from_bytes(GLib.Bytes.new(data),
        GdkPixbuf.Colorspace.RGB, True, 8, 16, 16, 64)


def button(name, widget=None):
    if widget is None:
        widget = Gtk.Button()
    widget.set_always_show_image(True)
    image = symbol(name)
    widget.set_image(image)
    return widget


def symbol(name):
    image = Gtk.Image()
    def paint(w):
        w.set_from_pixbuf(glyph(w, name))
    paint(image)
    image.connect('style-updated', paint)
    return image
