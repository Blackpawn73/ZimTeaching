# Copyright 2026 HoverEdit contributors
# License: GPL-2.0-or-later (same as Zim)

'''Emergency copies of unsaved edits.

Only used when the editor has to go away (plugin disabled, window
closed) while Zim could not save the page and the user cancelled Zim's
"Could not save page" dialog. The page is serialized with Zim's own
dumper and written to a separate folder outside the notebook; notebook
files are never written here.

No GTK dependency.
'''

import os
import logging
import datetime


logger = logging.getLogger('zim.plugins.hoveredit')


def recovery_folder():
	'''Folder for emergency copies: <XDG_CACHE_HOME>/zim/hoveredit-recovery'''
	try:
		from zim.config import XDG_CACHE_HOME
		base = XDG_CACHE_HOME.path
	except Exception:
		base = os.path.join(os.path.expanduser('~'), '.cache')
	return os.path.join(base, 'zim', 'hoveredit-recovery')


def write_recovery_copy(page, notebook=None, folder=None, now=None):
	'''Serialize the in-memory page with Zim's own dumper and write it
	to the recovery folder. Never writes inside the notebook.
	@returns: file path or None
	'''
	folder = folder or recovery_folder()
	now = now or datetime.datetime.now()
	try:
		fmt = getattr(page, 'format', None) or 'wiki'
		lines = page.dump(fmt)
		os.makedirs(folder, exist_ok=True)
		nbname = getattr(notebook, 'name', None) or 'notebook'
		safe = ''.join(c if (c.isalnum() or c in '-_') else '_' for c in '%s_%s' % (nbname, page.name))
		stem = os.path.join(folder, '%s_%s' % (safe, now.strftime('%Y%m%d-%H%M%S')))
		path = stem + '.txt'
		n = 1
		while os.path.exists(path): # never overwrite an earlier copy
			n += 1
			path = '%s_%i.txt' % (stem, n)
		with open(path, 'x', encoding='utf-8') as fh:
			fh.write(''.join(lines))
		logger.error('HoverEdit: unsaved changes of "%s" written to %s', page.name, path)
		return path
	except Exception:
		logger.exception('HoverEdit: could not write recovery copy for %s', getattr(page, 'name', page))
		return None
