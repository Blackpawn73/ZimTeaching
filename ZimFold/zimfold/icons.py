# SPDX-License-Identifier: GPL-2.0-or-later
"""Small, self-contained chevrons, independent of GTK themes and symbol fonts."""
from functools import lru_cache
from gi.repository import GdkPixbuf, GLib


@lru_cache(maxsize=2)
def arrow(folded):
    # Supersample a rounded square with a white right/down chevron.
    size = 16
    color = (0, 76, 158) if folded else (21, 107, 175)
    data = bytearray()
    for j in range(size):
        for i in range(size):
            filled = ink = 0
            for n in range(16):
                x = i + (n % 4 + .5) / 4 - 8
                y = j + (n // 4 + .5) / 4 - 8
                if max(0, abs(x) - 4)**2 + max(0, abs(y) - 4)**2 > 16:
                    continue
                filled += 1
                u, v = (y, x) if folded else (x, y)
                if abs(abs(u) + v - 1.8) <= 1.45 and abs(u) - v <= 6:
                    ink += 1
            data.extend(c + (255 - c) * ink // max(1, filled) for c in color)
            data.append(round(255 * filled / 16))
    return GdkPixbuf.Pixbuf.new_from_bytes(GLib.Bytes.new(bytes(data)),
        GdkPixbuf.Colorspace.RGB, True, 8, size, size, size * 4)
