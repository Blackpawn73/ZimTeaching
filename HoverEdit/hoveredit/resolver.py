# Copyright 2026 HoverEdit contributors
# License: GPL-2.0-or-later (same as Zim)

'''Hyperlink classification and target resolution.

Uses only Zim's own link logic:
  - L{zim.parse.links.link_type} to decide whether a link is a page link
  - L{zim.notebook.HRef.new_from_wiki_link} to parse the link
  - C{notebook.pages.resolve_link()} (index based) to resolve relative,
    absolute ("+child", ":abs") and floating links exactly like Zim does
    when the link is clicked (see C{PageView._do_activate_link})
  - C{notebook.get_page()} to obtain the shared, cached L{Page} object

No GTK dependency.
'''

import logging
import os
import re
from collections import namedtuple

try:
	from zim.parse.links import link_type # Zim >= 0.76
except ImportError: # pragma: no cover
	from zim.parsing import link_type # Zim <= 0.75
from zim.notebook import HRef

try:
	from zim.notebook.notebook import PageNotAvailableError
except ImportError: # pragma: no cover - defensive, location stable since 0.70
	PageNotAvailableError = None


logger = logging.getLogger('zim.plugins.hoveredit')


KIND_PAGE = 'page'               # existing page with content -> editor
KIND_MISSING = 'missing'         # resolves, but there is no content yet
KIND_UNAVAILABLE = 'unavailable' # cannot be shown (not a wiki file, error)


#: Result of L{resolve_target()}
#: kind: one of the KIND_* constants
#: href: the original href string
#: path: resolved L{Path} (or None for errors)
#: anchor: anchor id or None
#: page: the L{Page} object (only for KIND_PAGE / KIND_MISSING)
#: reason: short human readable string for KIND_UNAVAILABLE
Target = namedtuple('Target', ('kind', 'href', 'path', 'anchor', 'page', 'reason'))


def href_from_link(link):
	'''Normalize the C{link} argument of the TextView "link-enter" signal.

	Zim passes a dict with at least an "href" key (from
	C{TextBuffer.get_link_data()}), image links pass a minimal dict.
	@returns: the href string or C{None}
	'''
	if isinstance(link, dict):
		href = link.get('href')
	else:
		href = link
	if not isinstance(href, str):
		return None
	href = href.strip()
	return href or None


def is_page_link(href):
	'''Cheap check (regex only, no notebook access) used on every
	"link-enter" event. External URLs, e-mail, file paths, notebook links
	and interwiki links are all rejected.
	'''
	if not href:
		return False
	try:
		return link_type(href) == 'page'
	except Exception:
		logger.debug('link_type() failed for %r', href, exc_info=True)
		return False


def resolve_target(notebook, source, href):
	'''Resolve a page link the same way Zim does when it is clicked.

	Never creates a page: C{notebook.get_page()} only returns a cached
	or new in-memory L{Page} object, nothing is written to disk.

	@param notebook: the L{Notebook}
	@param source: L{Path} of the page that contains the link
	@param href: href string (must be a page link)
	@returns: a L{Target}
	'''
	try:
		h = HRef.new_from_wiki_link(href)
	except (ValueError, AssertionError) as err:
		return Target(KIND_UNAVAILABLE, href, None, None, None, 'Invalid page name: %s' % err)

	try:
		path = notebook.pages.resolve_link(source, h)
	except Exception as err:
		logger.debug('resolve_link failed for %r', href, exc_info=True)
		return Target(KIND_UNAVAILABLE, href, None, h.anchor, None, 'Could not resolve link: %s' % err)

	try:
		page = notebook.get_page(path)
	except Exception as err:
		if PageNotAvailableError is not None and isinstance(err, PageNotAvailableError):
			return Target(KIND_UNAVAILABLE, href, path, h.anchor, None, 'File exists but is not a wiki page')
		logger.debug('get_page failed for %r', path, exc_info=True)
		return Target(KIND_UNAVAILABLE, href, path, h.anchor, None, 'Could not open page: %s' % err)

	if page is None:
		return Target(KIND_UNAVAILABLE, href, path, h.anchor, None, 'Page can not be opened')

	try:
		has_content = page.hascontent
	except Exception as err:
		return Target(KIND_UNAVAILABLE, href, path, h.anchor, None, 'Could not read page: %s' % err)

	kind = KIND_PAGE if has_content else KIND_MISSING
	return Target(kind, href, path, h.anchor, page, None)


def source_size(page):
	'''Size in bytes of the page source file, or 0 if unknown/missing'''
	try:
		f = page.source_file
		return f.size() if f.exists() else 0
	except Exception:
		return 0


def has_loaded_buffer(page):
	'''True if the page already has a TextBuffer (i.e. it is or was shown
	in some PageView). Uses only the public C{get_textbuffer()} API
	without a constructor, which never creates a buffer.
	'''
	try:
		return page.get_textbuffer() is not None
	except Exception:
		return False


def _download_name(name):
	"""Recognize the same local Downloads path in the forms used by Zim."""
	if name[:12].lower() == '~/downloads/':
		return name[12:]
	if os.name != 'nt':
		return None
	if name.lower().startswith('file:///'):
		from urllib.parse import unquote
		name = unquote(name[8:]).replace('\\', '/')
	if not re.match(r'^[A-Za-z]:/', name):
		return None
	prefix = os.path.expanduser('~').replace('\\', '/').rstrip('/') + '/Downloads/'
	if name[:len(prefix)].lower() == prefix.lower():
		return name[len(prefix):]
	return None


def _deck_link(href):
	"""Recognise local PPTX paths without touching the file before approval.

	Do not interpret a bare Zim page name, UNC share, web URL or Zim
	document-root link as a machine-local absolute path.
	"""
	name = href.replace('\\', '/')
	suffix = re.search(r'(?i)#slide=([1-9][0-9]{0,5})\Z', name)
	page = int(suffix[1]) if suffix else 1
	if suffix:
		name = name[:suffix.start()]
	uri = name.lower().startswith('file:/')
	if uri:
		from urllib.parse import urlsplit, unquote
		try:
			u = urlsplit(name)
			if u.netloc.lower() not in ('','localhost') or u.query or u.fragment:
				return None
			name = unquote(u.path,errors='strict').replace('\\','/')
		except (ValueError,UnicodeError):
			return None
		if re.match('^/[a-zA-Z]:/',name):
			name = name[1:]
	if not name.lower().endswith('.pptx') or any(ord(c)<32 or c in '?*<>|"' for c in name):
		return None
	if name.startswith(('./','../')):
		if ':' in name:
			return None
		return name, 'pptx', page
	if name.startswith('~/'):
		tail = name[2:]
		if tail[:10].lower()=='downloads/':
			name = '~/Downloads/'+tail[10:]
	elif re.match('^[A-Za-z]:/', name) and os.name=='nt':
		tail = name[3:]
		name = name[0].upper()+name[1:]
	elif uri and os.name!='nt' and name.startswith('/') and not name.startswith('//'):
		tail = name[1:]
	else:
		return None
	if ':' in tail or any(part in ('', '.', '..') or part.endswith((' ', '.')) or
			re.fullmatch(r'(?i)(con|prn|aux|nul|com[0-9¹²³]|lpt[0-9¹²³])',part.split('.')[0].rstrip())
			for part in tail.split('/')):
		return None
	return name, 'pptx', page


def attachment_link(href):
	"""Classify without touching disk. A bare name like Notes.txt is a Zim page."""
	if not isinstance(href,str) or not href or len(href)>4096:
		return None
	if '.pptx' in href.lower() or href.lower().startswith('file:/'):
		deck = _deck_link(href)
		if deck is not None:
			return deck
	name, sep, fragment = href.replace('\\', '/').partition('#')
	if not name.startswith(('./', '../')):
		tail = _download_name(name)
		if not tail or any(part in ('', '.', '..') for part in tail.split('/')):
			return None
		name = '~/Downloads/' + tail
	if any(c in name for c in (':', '?', '\x00', '\n', '\r')):
		return None
	ext = name.rsplit('.', 1)[-1].lower()
	if ext not in ('png', 'jpg', 'jpeg', 'gif', 'bmp', 'txt', 'md', 'markdown',
			'csv', 'tsv', 'html', 'htm', 'pdf'):
		return None
	prefix = 'page=' if ext=='pdf' else None
	if sep and (not prefix or not re.fullmatch(prefix+r'[1-9][0-9]{0,5}', fragment, re.I)):
		return None
	return name, ext, int(fragment[len(prefix):]) if sep else 1


def web_link(href):
	# A hover must never perform DNS or any network request.
	if not isinstance(href, str) or len(href)>4096 or any(ord(c)<32 for c in href):
		return None
	if href.lower().startswith('www.'):
		href = 'https://' + href
	if not href.lower().startswith(('http://','https://')):
		return None
	from urllib.parse import urlsplit
	try:
		u = urlsplit(href)
		if u.hostname and u.username is None and '\\' not in href and not any(c.isspace() for c in u.netloc):
			return href
	except ValueError:
		pass
	return None
