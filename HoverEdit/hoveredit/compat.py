# Copyright 2026 HoverEdit contributors
# License: GPL-2.0-or-later (same as Zim)

'''Helpers that depend on Zim internals. Everything that touches
undocumented Zim attributes lives here or is listed in ARCHITECTURE.md
("Dependency on Zim internals"). All helpers fail soft.

No GTK dependency.
'''

import logging


logger = logging.getLogger('zim.plugins.hoveredit')


def _refers_to(callback, owners):
	'''True if C{callback} is a bound method of, or a closure over, one
	of the objects in C{owners}'''
	target = getattr(callback, '__self__', None)
	if target is not None and any(target is o for o in owners):
		return True
	target = getattr(callback, '_instance', None) # zim BoundSignalHandler
	if target is not None and any(target is o for o in owners):
		return True
	for cell in (getattr(callback, '__closure__', None) or ()):
		try:
			value = cell.cell_contents
		except ValueError:
			continue
		if any(value is o for o in owners):
			return True
	return False


def release_zim_signal_handlers(emitter, owners):
	'''Disconnect handlers on a zim L{SignalEmitter} that belong to
	C{owners}.

	Relies on the internal C{_signal_handlers} dict of
	C{zim.signals.SignalEmitter} (stable since 0.70) and on the public
	C{disconnect(id)}. Fails soft: returns the number of handlers
	removed, 0 if the internals are not as expected.
	'''
	handlers = getattr(emitter, '_signal_handlers', None)
	if not isinstance(handlers, dict):
		return 0
	removed = 0
	for items in list(handlers.values()):
		for item in list(items):
			try:
				callback = item[2]
			except (TypeError, IndexError):
				continue
			if _refers_to(callback, owners):
				try:
					if emitter.disconnect(id(item)):
						removed += 1
				except Exception:
					logger.debug('Could not disconnect %r', item, exc_info=True)
	return removed
