# SPDX-License-Identifier: GPL-2.0-or-later
"""Read only existing local thumbnails. No plugin callbacks, network fetch or TeX."""
import os
import stat
import weakref
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from gi.repository import GdkPixbuf, GLib

WORKER = ThreadPoolExecutor(max_workers=1, thread_name_prefix='HoverEdit-image')
MAX_FILE = 12 * 1024 * 1024
MAX_PIXELS = 16000000
CACHE_BYTES = 6 * 1024 * 1024
FORMATS = {'.png':'png', '.jpeg':'jpeg', '.jpg':'jpeg', '.gif':'gif', '.bmp':'bmp'}


def _local(root, folder, src):
    # Reject URLs, drive-relative names, UNC paths and alternate data streams
    # before doing any IO. Resolve normal ../ references inside the notebook.
    name = src.replace('\\', '/')
    if not name or ':' in name or name.startswith(('/', '~')) or '\x00' in name:
        return None
    if root.startswith(('//', '\\\\')) or folder.startswith(('//', '\\\\')):
        return None
    root = os.path.realpath(root)
    path = os.path.realpath(os.path.join(folder, name))
    if os.path.commonpath([root, path]) != root:
        return None
    return path


def _decode(path, fmt, width, height, full=False):
    # Only feed the matching raster loader. Inspect the dimensions first.
    signatures = {'png': b'\x89PNG\r\n\x1a\n', 'jpeg': b'\xff\xd8\xff', 'gif': b'GIF8', 'bmp': b'BM'}
    with open(path, 'rb') as f:
        if not f.read(12).startswith(signatures[fmt]):
            return None
    info = GdkPixbuf.Pixbuf.get_file_info(path)
    if not info or not info[0] or info[0].get_name() != fmt:
        return None
    w, h = info[1:]
    if min(w, h) <= 0 or w*h > MAX_PIXELS or max(w,h) > 20000:
        return None
    scale = (min(1., width/w, height/h) if full else
             min(1., (width or 540)/w, 540/w, (height or 140)/h, 140/h))
    pix = GdkPixbuf.Pixbuf.new_from_file_at_scale(path, max(1,round(w*scale)),
                                                  max(1,round(h*scale)), True)
    return pix.apply_embedded_orientation() or pix


def _matte(pix):
    # Zim stores both light and dark equation ink on transparent backgrounds.
    if not pix.get_has_alpha():
        return pix
    raw = pix.get_pixels()
    ink = [raw[i-2] for i in range(3, len(raw), 4) if raw[i] > 100]
    color = 0x24282dff if ink and sum(ink) > 136*len(ink) else 0xffffffff
    w, h = pix.get_width(), pix.get_height()
    result = GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, False, 8, w, h)
    result.fill(color)
    pix.composite(result, 0, 0, w, h, 0, 0, 1, 1, GdkPixbuf.InterpType.NEAREST, 255)
    return result


class Thumbnails:
    """One cache per root editor. Worker-only access serializes LRU operations."""
    def __init__(self):
        self.items = OrderedDict()
        self.size = 0

    def get(self, root, folder, item):
        try:
            path = _local(root, folder, item.src)
            fmt = path and FORMATS.get(os.path.splitext(path)[1].lower())
            if not fmt:
                return None
            st = os.stat(path)
            if not stat.S_ISREG(st.st_mode) or not 0 < st.st_size <= MAX_FILE:
                return None
            key = path, st.st_mtime_ns, st.st_size, item.width, item.height, item.equation
            if key in self.items:
                self.items.move_to_end(key)
                return self.items[key]
            pix = _decode(path, fmt, item.width, item.height)
            if pix is None:
                return None
            if item.equation:
                pix = _matte(pix)
            self.items[key] = pix
            self.size += pix.get_byte_length()
            while self.size > CACHE_BYTES or len(self.items) > 64:
                self.size -= self.items.popitem(last=False)[1].get_byte_length()
            return pix
        except (OSError, ValueError, TypeError, GLib.Error, OverflowError):
            return None

    def request(self, card, root, folder, items):
        ref, serial = weakref.ref(card), card.serial
        def load():
            images = tuple(self.get(root, folder, item) for item in items)
            GLib.idle_add(_deliver, ref, serial, images)
        return WORKER.submit(load)


def _deliver(ref, serial, images):
    card = ref()
    if card is not None and card.serial == serial:
        card.loaded(images)
    return False
