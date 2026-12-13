# SPDX-License-Identifier: GPL-2.0-or-later
"""Outline ranges use zero-based lines and an exclusive end."""
from collections import namedtuple

Section = namedtuple('Section', 'line level title end kind', defaults=('heading',))


def sections(headings, stop):
    """Stop each section at the next equal or shallower heading."""
    result = []
    stack = []
    for line, level, title in headings:
        while stack and result[stack[-1]].level >= level:
            i = stack.pop()
            result[i] = result[i]._replace(end=line)
        stack.append(len(result))
        result.append(Section(line, level, title, stop))
    return [s for s in result if s.end > s.line + 1]


def all_folds(items):
    # A single leading H1 covering other headings is normally the page title.
    if len(items) > 1 and items[0].line == 0 and items[0].kind == 'heading' and items[0].level == 1 and items[0].end > items[-1].line:
        return items[1:]
    return items


def visible(items, folded):
    stop = -1
    for s in items:
        if s.line >= stop:
            yield s
            if s.line in folded:
                stop = s.end


def containing(items, line):
    return next((s for s in reversed(items) if s.line <= line < s.end), None)


def branches(rows):
    """Fold only contiguous list items. A gap ends the entire current list."""
    result = []
    stack = []
    previous = -2
    for line, indent, title in rows:
        while stack and (line != previous + 1 or result[stack[-1]].level >= indent):
            i = stack.pop()
            result[i] = result[i]._replace(end=previous + 1)
        stack.append(len(result))
        result.append(Section(line, indent, title, line + 1, 'list'))
        previous = line
    for i in stack:
        result[i] = result[i]._replace(end=previous + 1)
    return [s for s in result if s.end > s.line + 1]
