# SPDX-License-Identifier: GPL-2.0-or-later
"""Stage private draft images in memory. Publish only validated, referenced files."""
import hashlib
import logging
import os
from pathlib import Path
import re
from gi.repository import GdkPixbuf
from .media import MAX_FILE, MAX_PIXELS, _local, _matte
from .revision import Refused

log = logging.getLogger('zim.plugins.hoveredit')
MAX_TOTAL = 24 * 1024 * 1024
MAX_TEX = 65536


def check_size(width, height):
    if min(width, height) <= 0 or width * height > MAX_PIXELS or max(width, height) > 20000:
        raise Refused('Image too large. Use an image under 16 megapixels.')


def read_image(path):
    if os.path.getsize(path) > MAX_FILE:
        raise Refused('Choose an image under 12 MiB.')
    info = GdkPixbuf.Pixbuf.get_file_info(str(path))
    if not info or not info[0] or info[0].get_name() not in ('png', 'jpeg', 'bmp', 'gif'):
        raise Refused('Choose a PNG, JPEG, BMP or GIF image.')
    check_size(*info[1:])
    pix = GdkPixbuf.Pixbuf.new_from_file(str(path))
    return pix.apply_embedded_orientation() or pix


def thumbnail(pix, tex):
    w, h = pix.get_width(), pix.get_height()
    scale = min(1., 540/w, 140/h)
    if scale < 1:
        pix = pix.scale_simple(max(1, round(w*scale)), max(1, round(h*scale)),
                               GdkPixbuf.InterpType.BILINEAR)
    return _matte(pix) if tex is not None else pix


def png_preview(data, tex):
    if len(data) > MAX_FILE or not data.startswith(b'\x89PNG\r\n\x1a\n') or data[12:16] != b'IHDR':
        raise Refused('Invalid or oversized preview.')
    check_size(int.from_bytes(data[16:20], 'big'), int.from_bytes(data[20:24], 'big'))
    loader = GdkPixbuf.PixbufLoader.new_with_type('png')
    loader.write(data)
    loader.close()
    return thumbnail(loader.get_pixbuf(), tex)


class PendingFiles:
    def __init__(self):
        self.items = {}
        self.used = set()
        self.created = []

    def add(self, pix, tex=None, original=None, fingerprint=None):
        check_size(pix.get_width(), pix.get_height())
        ok, data = pix.save_to_bufferv('png', [], [])
        if not ok:
            raise Refused('Cannot encode image.')
        src = './he-' + os.urandom(12).hex() + '.png'
        if original in self.items:
            _, _, original, fingerprint = self.items[original]
        self._remember(src, bytes(data), tex, original, fingerprint)
        return src

    def _remember(self, src, data, tex, original, fingerprint):
        if not re.fullmatch(r'\./he-[0-9a-f]{24}\.png', src) or src in self.items:
            raise Refused('Invalid draft attachment name.')
        if tex is not None and (not tex.strip() or len(tex.encode('utf8')) > MAX_TEX):
            raise Refused('Equation empty or too large.')
        if (len(data) > MAX_FILE or len(self.items) >= 24
                or len(data) + sum(len(v[0]) for v in self.items.values()) > MAX_TOTAL):
            raise Refused('Draft image limit reached. Save and reopen to add more.')
        self.items[src] = (data, tex, original, fingerprint)

    def recovery(self):
        return {k: (v[0].hex(), *v[1:]) for k,v in self.items.items()}

    def recover(self, records):
        for src, (hexdata, tex, original, fingerprint) in records.items():
            data = bytes.fromhex(hexdata)
            self._remember(src, data, tex, original, fingerprint)
        return {k: png_preview(v[0], v[1]) for k,v in self.items.items()}

    def normalize(self, tokens):
        """Remove only our new tokens and map equation replacements to their original."""
        self.used.clear()
        result = []
        seq = iter(tokens)
        for k, v in seq:
            src = v.get('src') if k in ('img', 'object') else None
            if src not in self.items:
                result.append((k,v))
                continue
            _, tex, original, _ = self.items[src]
            equation = tex is not None
            if (src in self.used or next(seq, None) != ('/', k)
                    or (equation and (k != 'object' or v.get('type') != 'image+equation'))
                    or (not equation and k != 'img')):
                raise Refused('Unexpected draft attachment. Undo and insert it again.')
            if original:
                if not equation:
                    raise Refused('Only equations can be replaced.')
                result.extend(((k, dict(v, src=original)), ('/', k)))
            elif set(v) != ({'src', 'type'} if equation else {'src'}):
                raise Refused('Unexpected image attributes.')
            self.used.add(src)
        return result

    @staticmethod
    def equation_source(nb, page, src):
        folder = nb.get_attachments_dir(page).path
        if not src or not src.lower().endswith('.png'):
            raise Refused('Open this equation on the source page.')
        paths = [_local(nb.folder.path, folder, x) for x in (src, src[:-4]+'.tex')]
        if not all(paths) or any(not Path(p).is_file() for p in paths):
            raise Refused('Equation source missing. Open the source page.')
        image, script = map(Path, paths)
        if script.stat().st_size > MAX_TEX or image.stat().st_size > MAX_FILE:
            raise Refused('Equation too large. Use the source editor.')
        data, code = image.read_bytes(), script.read_bytes()
        stamp = hashlib.sha256(data).hexdigest() + hashlib.sha256(code).hexdigest()
        return data, code.decode('utf-8-sig'), stamp

    def publish(self, nb, page):
        if not self.used:
            return
        folder = Path(nb.get_attachments_dir(page).path)
        for src in self.used:
            _, _, original, stamp = self.items[src]
            if original and self.equation_source(nb, page, original)[2] != stamp:
                raise Refused('Equation changed on disk. Reopen the source.')
            path = folder / src[2:]
            if _local(nb.folder.path, str(folder), src) != os.path.realpath(path):
                raise Refused('Use a local attachment folder inside the notebook.')
        folder.mkdir(parents=True, exist_ok=True)
        for src in sorted(self.used):
            data, tex, _, _ = self.items[src]
            path = folder / src[2:]
            if tex is not None:
                self._create(path.with_suffix('.tex'), tex.encode('utf8'))
            self._create(path, data)

    def _create(self, path, data):
        # Exclusive creation also rejects dangling symlinks and existing files.
        with path.open('xb') as f:
            self.created.append((path, data, os.fstat(f.fileno())))
            f.write(data)

    def rollback(self):
        for path, data, identity in reversed(self.created):
            try:
                info = path.lstat()
                if (os.path.samestat(info, identity) and info.st_size <= len(data)
                        and data.startswith(path.read_bytes())):
                    path.unlink()
            except OSError:
                log.warning('Could not roll back %s', path)
        self.created.clear()
