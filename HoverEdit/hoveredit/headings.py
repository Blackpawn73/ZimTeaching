# SPDX-License-Identifier: GPL-2.0-or-later
"""Read native headings and anchors without clearing pending page edits."""
from zim.formats import heading_to_anchor
from .blocks import BlockIndex


def rows(page):
	"""Read the live buffer without acknowledging unsaved edits on its page."""
	buf = page.get_textbuffer()
	if buf is None:
		yield from tree_rows(page.get_parsetree())
	elif next(buf.iter_anchors_for_range(*buf.get_bounds()), None) is not None:
		yield from tree_rows(buf.get_parsetree())
	else:
		for n in range(buf.get_line_count()):
			level, text = buf.get_heading(n)
			if level and text:
				yield level, text, heading_to_anchor(text), False


def tree_rows(tree):
	yield from BlockIndex(tree).rows()


def ambiguous(page, name):
	"""Never direct a popup edit to the first of two copies of an ID."""
	buf = page.get_textbuffer()
	if buf is not None:
		return sum(n == name for _, n in buf.iter_anchors_for_range(*buf.get_bounds())) > 1
	tree = page.get_parsetree()
	if tree is None:
		return False
	return sum(bool(data) and data.get('name' if kind == 'anchor' else 'id') == name
		for kind, data in tree.iter_tokens() if kind in ('anchor', 'img', 'object', 'table')) > 1


def locate(buf, anchor):
	"""Prefer Zim's explicit IDs. Only bind an adjacent ID to a heading."""
	it = buf.find_anchor(anchor)
	if not hasattr(buf, 'get_heading'):
		return it, None
	if it is None:
		# Adjacent headings sometimes share one GTK style tag. Use the
		# individual line's title if native range lookup missed it.
		for line in range(buf.get_line_count()):
			level, text = buf.get_heading(line)
			if level and text and heading_to_anchor(text) == anchor:
				return buf.get_iter_at_line(line), line
		return None, None
	line = it.get_line()
	if buf.get_heading(line)[0]:
		return it, line
	if line and buf.get_heading(line-1)[0] and it.get_pixbuf() and buf.get_anchor_data(it):
		a, z = buf.get_line_bounds(line)
		if not a.get_text(z).strip():
			return it, line-1
	return it, None


class SectionPage:
	"""Read-only projection for a page owned by another editor. Never stored."""
	readonly = True
	modified = False
	def __init__(self, notebook, page, source, line):
		from zim.gui.pageview import TextBuffer
		from zim.gui.pageview.serialize import textbuffer_internal_insert_at_cursor as insert
		from zim.gui.pageview.serialize import textbuffer_internal_serialize_range as serialize
		self._source = page
		level = source.get_heading(line)[0]
		start = source.get_iter_at_line(line)
		end = source.get_end_iter()
		for n in range(line + 1, source.get_line_count()):
			next_level = source.get_heading(n)[0]
			if next_level and next_level <= level:
				end = source.get_iter_at_line(n)
				break
		self._buf = TextBuffer(notebook, page)
		insert(self._buf, serialize(source, start, end))
		self._buf.undostack.clear_undostack()
		self._buf.set_modified(False)
		self._buf.place_cursor(self._buf.get_start_iter())

	def get_textbuffer(self, constructor=None):
		return self._buf

	def __getattr__(self, name):
		return getattr(self._source, name)
