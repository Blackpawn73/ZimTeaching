# Copyright 2026 HoverEdit contributors
# License: GPL-2.0-or-later
"""One popup's bounded history. Never retain Page objects or text buffers."""
from collections import namedtuple

Visit = namedtuple('Visit', 'name anchor cursor', defaults=(None, None))


class History:
	def __init__(self, limit=50):
		self.limit = limit
		self.clear()

	def clear(self):
		self.visits = []
		self.index = -1

	def __len__(self):
		return len(self.visits)

	def visit(self, name, anchor=None):
		item = Visit(name, anchor)
		if self.visits and self.visits[self.index][:2] == item[:2]:
			return
		del self.visits[self.index + 1:]
		self.visits.append(item)
		if len(self.visits) > self.limit:
			self.visits.pop(0)
		self.index = len(self.visits) - 1

	def remember(self, cursor):
		if self.visits:
			self.visits[self.index] = self.visits[self.index]._replace(cursor=cursor)

	def destination(self, direction, wrap=True):
		if len(self) < 2:
			return None
		i = self.index + direction
		if not wrap and not 0 <= i < len(self):
			return None
		return i % len(self)
