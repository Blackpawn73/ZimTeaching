# SPDX-License-Identifier: GPL-2.0-or-later
"""Slide boundaries are logical lines in the current editor, including unsaved edits."""
import re
from dataclasses import dataclass, replace

BEGIN = re.compile(r'BEGIN\s+(?:(TITLE|CLOSING)(?:\s+SLIDE)?|SLIDE)(?:\s*:\s*(.+))?', re.I)
FIELD = re.compile(r'(TITLE|SUBTITLE|AUTHOR|HEADING|SUBHEADING|FOOTNOTE|CAPTION)\s*:\s*(.*)', re.I)
SETTING = re.compile(r'(?:(HEADING|SUBTITLE|BODY)\s+FONT|(OUTLINE))\s*:\s*(.*)', re.I)
END = re.compile(r'END\s+SLIDE', re.I)


class DeckError(ValueError):
    pass


@dataclass(frozen=True)
class Slide:
    title: str
    start: int
    end: int
    parts: tuple
    kind: str = 'slide'
    subtitle: str = ''
    author: str = ''
    notes: tuple = ()
    directives: tuple = ()
    picture: str = ''
    rows: tuple = ()
    scheme: str = ''
    options: tuple = ()

    def footnote(self, step):
        return '   •   '.join(text for stage, text in self.notes if stage <= step)


@dataclass(frozen=True)
class Heading:
    level: int
    title: str


@dataclass(frozen=True)
class Region:
    start: int
    end: int
    caption: str = ''
    caption_step: int = 0


@dataclass(frozen=True)
class Cell:
    parts: tuple
    image: str = ''
    image_step: int = 0
    caption: str = ''
    caption_step: int = 0


def regions(lines, parts, boundaries, captions, directives):
    """Split independently of reveal steps. Never give a cell a third column."""
    if not boundaries and not captions:
        return ()
    rows = [[]]
    first = parts[0][0]
    for last, marker in boundaries + [(parts[-1][1], None)]:
        row = rows[-1]
        if marker == 'COLUMN' and row:
            raise DeckError('Line %d starts a third column. Use ROW or start another slide.' % (last+1))
        if marker == 'ROW' and len(rows) == 2:
            raise DeckError('Line %d starts a third row. Start another slide.' % (last+1))
        if not any(lines[i][0].strip() and directives.get(i, True) is not None
                   for a,z in parts for i in range(max(a,first), min(z,last))):
            raise DeckError('Empty cell near line %d. Insert a picture or text.' % (last+1))
        labels = [v for i,v in captions.items() if first <= i < last]
        if len(labels)>1:
            raise DeckError('Use one CAPTION per cell. Check line %d.' % (first+1))
        row.append(Region(first,last,*(labels[0] if labels else ('',0))))
        if marker == 'ROW':
            rows.append([])
        first = last+1
    return tuple(tuple(row) for row in rows)


def parse(lines):
    """Input is (text, eligible_as_marker, heading). Output ranges are [start, end)."""
    deck = []
    scheme = ''
    options = {}
    opened = None
    parts = []

    def add_part(first, last, allow_empty=False):
        while first < last and not lines[first][0].strip():
            first += 1
        while last > first and not lines[last-1][0].strip():
            last -= 1
        if first == last and not allow_empty:
            raise DeckError('Line %d has no slide content before it. Add content or remove the extra PAUSE.' % (last+1))
        parts.append((first, last))

    for n, (raw, plain, heading) in enumerate(lines):
        if not plain:
            continue
        token = raw.strip()
        if not deck and opened is None and token.upper().startswith('SCHEME:'):
            if scheme:
                raise DeckError('Use one SCHEME before the first slide. Check line %d.' % (n+1))
            scheme = token.split(':',1)[1].strip().capitalize()
            if scheme not in ('Grey','Classic','Custom'):
                raise DeckError('Line %d needs SCHEME: Grey, Classic or Custom.' % (n+1))
            continue
        setting = SETTING.fullmatch(token) if not deck and opened is None else None
        if setting:
            key = (setting[1] or setting[2]).lower()
            value = setting[3].strip()
            if key in options:
                raise DeckError('Repeated presentation setting on line %d.' % (n+1))
            if key == 'outline':
                if value.lower() not in ('expanded','collapsed'):
                    raise DeckError('Line %d needs OUTLINE: Expanded or Collapsed.' % (n+1))
                options[key] = value.capitalize()
            else:
                family, sep, size = value.partition(',')
                points = None
                if sep:
                    match = re.fullmatch(r'([0-9]{1,2})\s*(?:pt)?', size.strip(), re.I)
                    if not match or int(match[1]) > 96:
                        raise DeckError('Line %d needs a size from 0 to 96 after the comma.' % (n+1))
                    points = int(match[1])
                if not value:
                    raise DeckError('Give a font family or size on line %d.' % (n+1))
                options[key] = (family.strip(),points)
            continue
        begin = BEGIN.fullmatch(token)
        if begin:
            if opened is not None:
                raise DeckError('Line %d starts another slide. Close the slide on line %d first.' % (n+1, opened+1))
            opened, first, parts = n, n+1, []
            kind = (begin.group(1) or 'slide').lower()
            fields, notes, directives = {}, [], {}
            boundaries, captions = [], {}
            if begin.group(2):
                fields['title'] = begin.group(2).strip()
        elif END.fullmatch(token):
            if opened is None:
                raise DeckError('Line %d has an END SLIDE without a matching BEGIN SLIDE.' % (n+1))
            add_part(first, n, allow_empty=kind != 'slide' and not parts)
            a, z = parts[0]
            title = fields.get('title', '')
            if not title and a < z and lines[a][2]:
                title = lines[a][2]
                a += 1
                while a < z and not lines[a][0].strip():
                    a += 1
                parts[0] = (a, z)
            if kind == 'closing' and not title:
                title = 'Thank you'
            if kind == 'title' and not title:
                raise DeckError('Line %d needs a presentation title.' % (opened+1))
            deck.append(Slide(title, opened, n, tuple(parts), kind,
                              fields.get('subtitle',''), fields.get('author',''),
                              tuple(notes), tuple(directives.items()),
                              rows=regions(lines, parts, boundaries, captions, directives), scheme=scheme, options=tuple(options.items())))
            opened = None
        elif opened is not None and token.upper() == 'PAUSE':
            add_part(first, n)
            first = n+1
        elif opened is not None:
            if kind == 'slide' and token.upper() in ('ROW','COLUMN'):
                boundaries.append((n,token.upper()))
                directives[n] = None
                continue
            match = FIELD.fullmatch(token)
            if not match:
                continue
            key, value = match[1].lower(), match[2].strip()
            if not value:
                raise DeckError('Line %d needs text after %s.' % (n+1,key.upper()))
            if key in ('heading','subheading'):
                directives[n] = Heading(2 if key == 'heading' else 3, value)
            else:
                directives[n] = None
                if key == 'caption':
                    if kind != 'slide':
                        raise DeckError('Use FOOTNOTE on a title or closing slide. Check line %d.' % (n+1))
                    captions[n] = (value, len(parts))
                elif key == 'footnote':
                    notes.append((len(parts), value))
                else:
                    if parts or key in fields:
                        raise DeckError('Use %s once before the first PAUSE. Check line %d.' % (key.upper(), n+1))
                    fields[key] = value
    if opened is not None:
        raise DeckError('Missing END SLIDE for the slide beginning on line %d.' % (opened+1))
    if not deck:
        raise DeckError('No slides found. Choose Insert → Slide or put BEGIN SLIDE and END SLIDE on separate plain lines.')
    return deck


def snapshot(buf):
    lines = []
    for n in range(buf.get_line_count()):
        a, b = buf.get_line_bounds(n)
        text = a.get_slice(b).rstrip('\n')
        heading = buf.get_heading(n)[1]
        plain = False
        if text.strip() and not heading and text.strip().upper().startswith(('SCHEME','BODY','OUTLINE','BEGIN','END','PAUSE','TITLE','SUBTITLE','AUTHOR','HEADING','SUBHEADING','FOOTNOTE','COLUMN','ROW','CAPTION')):
            # Ignore marker lookalikes in styled text, links, lists and code, even
            # when the opening characters are whitespace. Ignore visibility tags.
            it = a.copy()
            plain = True
            while it.compare(b) < 0 and not it.ends_line():
                if any(getattr(t, 'zim_tag', None) for t in it.get_tags()):
                    plain = False
                    break
                if not it.forward_to_tag_toggle(None):
                    break
        lines.append((text, plain, heading))
    slides = parse(lines)
    def fragment(a, z):
        if a >= z:
            return None
        return buf.get_parsetree((buf.get_iter_at_line(a), buf.get_iter_at_line(z)))
    def image_at(i):
        if lines[i][0].strip() != '\ufffc':
            return ''
        it = buf.get_iter_at_line(i)
        while not it.ends_line() and it.get_char().isspace():
            it.forward_char()
        data = buf.get_image_data(it)
        if data and not data.get('type') and not buf.get_link_data(it):
            return data.get('src') or ''
        return ''

    def content(a,z,skip,trim=False):
        if trim:
            while a < z and (not lines[a][0].strip() or skip.get(a,True) is None):
                a += 1
            while z > a and (not lines[z-1][0].strip() or skip.get(z-1,True) is None):
                z -= 1
        runs = []
        start = a
        for i in range(a,z):
            if i not in skip:
                continue
            if start < i:
                runs.append(fragment(start,i))
            if skip[i] is not None:
                runs.append(skip[i])
            start = i+1
        if start < z:
            runs.append(fragment(start,z))
        return tuple(runs) if len(runs)>1 else runs[0] if runs else None

    def cell(region, slide, skip):
        spans = [(max(a,region.start), min(z,region.end)) for a,z in slide.parts]
        nonblank = [(j,step) for step,(a,z) in enumerate(spans) for j in range(a,z)
                    if lines[j][0].strip() and skip.get(j, True) is not None]
        src = image_at(nonblank[0][0]) if len(nonblank)==1 else ''
        parts = tuple(None if src or a>=z else content(a,z,skip,True) for a,z in spans)
        return Cell(parts,src,nonblank[0][1] if src else 0,region.caption,region.caption_step)

    result = []
    for slide in slides:
        skip = dict(slide.directives)
        picture = ''
        if slide.kind != 'slide':
            first, last = slide.parts[0]
            for i in range(first,last):
                picture = image_at(i)
                if picture:
                    skip[i] = None
                    break
        rows = ()
        if slide.rows:
            rows = tuple(tuple(cell(r,slide,skip) for r in row) for row in slide.rows)
        elif slide.kind == 'slide':
            # A single standalone picture fills the body. Linked images and
            # mixed content retain their normal Zim text view and link targets.
            visible = [i for a,z in slide.parts for i in range(a,z)
                       if lines[i][0].strip() and skip.get(i,True) is not None]
            if len(visible)==1 and image_at(visible[0]):
                region = Region(slide.parts[0][0], slide.parts[-1][1])
                rows = ((cell(region,slide,skip),),)
        parts = tuple(None if rows else content(a,z,skip,slide.kind!='slide')
                      for a,z in slide.parts)
        result.append(replace(slide, parts=parts, picture=picture, rows=rows))
    return result


class Position:
    def __init__(self, slides, cursor):
        self.slides = slides
        self.index = next((i for i, s in enumerate(slides) if s.start <= cursor <= s.end), 0)
        self.step = 0
        self.history = []

    def jump(self, index):
        if not 0 <= index < len(self.slides) or index == self.index:
            return False
        self.history.append((self.index, self.step))
        del self.history[:-64]
        self.index, self.step = index, 0
        return True

    def back(self):
        if not self.history:
            return False
        self.index, self.step = self.history.pop()
        return True

    @property
    def slide(self):
        return self.slides[self.index]

    def move(self, action):
        was = self.index, self.step
        if action == 'first':
            self.index = self.step = 0
        elif action == 'last':
            self.index = len(self.slides)-1
            self.step = len(self.slide.parts)-1
        elif action == 'next':
            if self.step + 1 < len(self.slide.parts):
                self.step += 1
            elif self.index + 1 < len(self.slides):
                self.index += 1
                self.step = 0
        elif action == 'prev':
            if self.step:
                self.step -= 1
            elif self.index:
                self.index -= 1
                self.step = len(self.slide.parts)-1
        return was != (self.index, self.step)
