# SPDX-License-Identifier: GPL-2.0-or-later
"""Per-page local view state. Never write into a notebook."""
from collections import Counter, defaultdict
from hashlib import sha256
import json
import logging
import os
from pathlib import Path
import tempfile
import unicodedata

from zim.config import basedirs

logger = logging.getLogger('zim.plugins.zimfold')
VERSION = 1


def digest(*values):
    encoded = json.dumps(values, ensure_ascii=False, separators=(',', ':'))
    return sha256(encoded.encode('utf-8')).hexdigest()[:32]


def state_path(buffer):
    cache = basedirs.XDG_CACHE_HOME
    page = getattr(buffer, 'page', None)
    folder = getattr(getattr(buffer, 'notebook', None), 'folder', None)
    if not cache or not folder or not page or not page.name:
        return None
    root = Path(cache.path) / 'zimfold' / 'v1'
    return root / digest(os.path.normcase(folder.path)) / (digest(page.name) + '.json')


def identities(buffer, items):
    """Parent path and label identify a branch. Resolve duplicate paths by body."""
    stack, rows = [], []
    for s in items:
        while stack and stack[-1][0] <= s.line:
            stack.pop()
        parent = stack[-1][1] if stack else ''
        it = buffer.get_iter_at_line(s.line)
        end = it.copy()
        end.forward_line()
        title = unicodedata.normalize('NFC', it.get_text(end).strip())
        key = digest(parent, s.kind, s.level, title)
        rows.append((s, key))
        stack.append((s.end, key))
    return rows


def signature(buffer, section):
    a = buffer.get_iter_at_line(section.line + 1)
    z = (buffer.get_iter_at_line(section.end) if section.end < buffer.get_line_count()
         else buffer.get_end_iter())
    return digest(buffer.get_slice(a, z, True))


def page_digest(buffer, rows):
    return digest(buffer.get_slice(*buffer.get_bounds(), True),
                  [(s.line, s.end, key) for s, key in rows])


def snapshot(buffer, items, marks):
    if not marks:
        return None
    rows = identities(buffer, items)
    counts = Counter(key for _, key in rows)
    # Duplicate branches that are identical even in content can only be
    # distinguished by position if the entire page is unchanged.
    details = {s.line: signature(buffer, s) for s, key in rows if counts[key] > 1}
    repeats = Counter((key, details[s.line]) for s, key in rows if s.line in details)
    records = []
    for s, key in rows:
        if s.line in marks:
            body = details.get(s.line)
            records.append([key, body, repeats[key, body] > 1, s.line])
    return {'version': VERSION, 'page': page_digest(buffer, rows) if details else None,
            'folds': records}


def match(buffer, items, data):
    if not isinstance(data, dict) or data.get('version') != VERSION:
        return set()
    rows = identities(buffer, items)
    groups = defaultdict(list)
    for s, key in rows:
        groups[key].append(s)
    same = bool(data.get('page')) and data['page'] == page_digest(buffer, rows)
    by_body = {}
    lines = set()
    for entry in data.get('folds', []):
        if not isinstance(entry, list) or len(entry) != 4:
            continue
        key, body, ambiguous, line = entry
        if not (isinstance(key, str) and isinstance(line, int)
                and isinstance(ambiguous, bool) and (body is None or isinstance(body, str))):
            continue
        candidates = groups.get(key, [])
        if not candidates:
            continue
        if body is None:
            if len(candidates) == 1:
                lines.add(candidates[0].line)
        elif same:
            if any(s.line == line for s in candidates):
                lines.add(line)
        elif not ambiguous:
            if key not in by_body:
                options = defaultdict(list)
                for s in candidates:
                    options[signature(buffer, s)].append(s.line)
                by_body[key] = options
            found = by_body[key].get(body, ())
            if len(found) == 1:
                lines.add(found[0])
    return lines


def load(path, buffer, items):
    if path is None:
        return set()
    try:
        with path.open('r', encoding='utf-8') as stream:
            return match(buffer, items, json.load(stream))
    except FileNotFoundError:
        return set()
    except (OSError, ValueError, TypeError, RecursionError):
        logger.warning('ZimFold could not read local folds. Opening expanded.')
        return set()


def save(path, buffer, items, marks):
    if path is None:
        return
    try:
        data = snapshot(buffer, items, marks)
        if data is None:
            try:
                path.unlink()
            except FileNotFoundError:
                pass
            return
        path.parent.mkdir(parents=True, exist_ok=True)
        temp = None
        try:
            with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=str(path.parent),
                                             prefix='.fold-', delete=False) as out:
                temp = out.name
                json.dump(data, out, separators=(',', ':'))
            os.replace(temp, path)
            temp = None
        finally:
            if temp is not None:
                try:
                    os.unlink(temp)
                except OSError:
                    pass
    except (OSError, ValueError, TypeError):
        logger.warning('ZimFold could not save local folds. Current view remains usable.')
