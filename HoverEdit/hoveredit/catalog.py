# SPDX-License-Identifier: GPL-2.0-or-later
"""Notebook-local heading search. Only immutable heading data survives the dialog."""
from collections import Counter
from heapq import nsmallest
from queue import SimpleQueue, Empty
from threading import Event, Thread
from weakref import WeakKeyDictionary
import unicodedata

from gi.repository import GLib
from zim.notebook import Path
from .headings import rows, tree_rows

_cache = WeakKeyDictionary()


def normal(text):
	text = unicodedata.normalize('NFKC', text).casefold()
	return ' '.join(text.replace('-', ' ').replace('_', ' ').replace(':', ' ').split())


def entries(name, headings):
	"""One link per resolvable ID, even if two headings share it."""
	counts = Counter(a for _, _, a, _ in headings)
	seen = set()
	result = []
	for level, title, anchor, stable in headings:
		if not anchor or anchor in seen:
			continue
		seen.add(anchor)
		result.append((level, title, anchor, counts[anchor] > 1, normal(title), normal(anchor), stable))
	return (normal(name), tuple(result))


def _read(layout, pending, output, stop):
	# No GTK or notebook index access here. Read only indexed page sources
	# through Zim's layout and parser. In particular, ignore heading-like
	# lines inside source blocks and verbatim paragraphs.
	for name, stamp in pending:
		if stop.is_set():
			return
		try:
			file, _ = layout.map_page(Path(name))
			fmt = layout.get_format(file)
			tree = fmt.Parser().parse(file.read(), file_input=True)
			value = entries(name, list(tree_rows(tree)))
		except Exception:
			value = None
		output.put((name, stamp, value))
	output.put(None)


class Catalog:
	def __init__(self, nb, source, updated):
		self.data = {}
		self.failed = 0
		self.done = False
		self._stop = Event()
		self._queue = SimpleQueue()
		self._timer = None
		self._updated = updated
		self._cache = _cache.setdefault(nb, {})
		# The Zim index exposes names and modification times in a single
		# query. Never keep a database cursor open across the event loop.
		names = {p.name: p.mtime for p in nb.pages.list_recent_changes() if p.hascontent}
		live = dict(getattr(nb, '_page_cache', {}))
		live[source.name] = source
		for name, page in live.items():
			if page.get_textbuffer() is None:
				continue
			try:
				self.data[name] = entries(name, list(rows(page)))
			except Exception:
				self.failed += 1
			# An editor can contain unsaved text. Never cache these rows as
			# the contents of a saved file.
			self._cache.pop(name, None)
			names.pop(name, None)
		for name in self._cache.keys() - names.keys():
			del self._cache[name]
		pending = []
		for name, stamp in names.items():
			cached = self._cache.get(name)
			if cached and stamp is not None and cached[0] == stamp:
				self.data[name] = cached[1]
			else:
				self._cache.pop(name, None)
				pending.append((name, stamp))
		self.total = len(self.data) + self.failed + len(pending)
		if pending:
			Thread(target=_read, args=(nb.layout, pending, self._queue, self._stop),
				name='HoverEditHeadingReader', daemon=True).start()
			self._timer = GLib.timeout_add(75, self._drain)
		else:
			self.done = True

	def _drain(self):
		changed = False
		for _ in range(1000):
			try:
				item = self._queue.get_nowait()
			except Empty:
				break
			changed = True
			if item is None:
				self.done = True
				self._timer = None
				break
			name, stamp, value = item
			if value is None:
				self.failed += 1
			else:
				self.data[name] = value
				self._cache[name] = (stamp, value)
		if changed and self._updated:
			self._updated()
		return not self.done and not self._stop.is_set()

	def close(self):
		self._stop.set()
		self._updated = None
		if self._timer is not None:
			GLib.source_remove(self._timer)
			self._timer = None

	def search(self, query, source_name, only, limit=50, stable_only=False):
		needle = normal(query)
		words = needle.split()
		def matches():
			for name, (page_text, sections) in self.data.items():
				for level, title, anchor, duplicate, text, slug, stable in sections:
					if (only and not level) or (stable_only and not stable):
						continue
					if not only and not stable_only and level == 1 and text == normal(name.rsplit(':',1)[-1]):
						continue
					if not words:
						rank = 5
					elif needle == text or needle == slug:
						rank = 0
					elif text.startswith(needle) or slug.startswith(needle):
						rank = 1
					elif needle in text or needle in slug:
						rank = 2
					elif all(w in text or w in slug for w in words):
						rank = 3
					elif (any(w in text or w in slug for w in words)
							and all(w in text or w in slug or w in page_text for w in words)):
						rank = 4
					else:
						continue
					yield (rank, name != source_name, len(text), text, name, level, title, anchor, duplicate, stable)
		return nsmallest(limit, matches())
