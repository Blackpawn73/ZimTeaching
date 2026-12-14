# Copyright 2026 HoverEdit contributors
# License: GPL-2.0-or-later (same as Zim)
#
# HoverEdit - editable floating page previews for Zim Desktop Wiki.
#
# Install by copying this "hoveredit" folder into the Zim plugin folder
# (Linux: ~/.local/share/zim/plugins, Windows: %APPDATA%\zim\data\zim\plugins)
# and enable "HoverEdit" in Edit > Preferences > Plugins.

'''HoverEdit plugin: hover over an internal link to see the linked page
in a floating editor and edit it in place.

Module layout (see ARCHITECTURE.md):
  - prefs.py       preference definitions and validation (no GTK)
  - controller.py  interaction state machine (no GTK)
  - resolver.py    link classification and resolution (Zim API, no GTK)
  - editor.py      editor lifecycle and saving (native Zim PageView)
  - history.py     bounded, per-preview Back and Forward history
  - detached.py    native secondary windows and save handling
  - shortcuts.py   active Zim key bindings for the focused editor
  - insertmenu.py  page-local insertion and formatting (native Zim actions)
  - popup.py       floating container (Gtk.Popover)
  - session.py     glue for one host editor
'''

import logging
import weakref

from zim.plugins import PluginClass
from zim.actions import action
from zim.gui.pageview import PageViewExtension

from .prefs import PLUGIN_PREFERENCES
from .session import HoverSession

import builtins
_ = getattr(builtins, '_', None) or (lambda text: text) # Zim installs gettext '_'


__version__ = '0.11.3'

logger = logging.getLogger('zim.plugins.hoveredit')


class HoverEditPlugin(PluginClass):

	plugin_info = {
		'name': _('HoverEdit'), # T: plugin name
		'description': _(
			'Hover over a link to another page to show that page in a '
			'floating editor next to the link. Preview files, slides and web cards. Use Tools → Prepare presentation before a lecture. Click into it to edit the '
			'linked page in place. Start a missing page by typing. Insert links, images and enabled objects inside previews. '
			'Ctrl+hover inside a preview to follow a link in place. Use Back and Forward within it. Use Insert → Mark Stable Block for persistent references. Use Ctrl+Shift+H to search pages, headings and blocks, then Ctrl+Enter to show an excerpt inline. Click Edit on an excerpt to draft changes and Ctrl+S to save the source. Enable ZimFold 0.6 for section previews. Changes use '
			"Zim's normal saving. Esc closes one level. Shift+Esc closes all.\n\n"
			'Version %s. This is a third-party plugin (experimental).'
		) % __version__, # T: plugin description
		'author': 'HoverEdit contributors',
	}

	plugin_preferences = PLUGIN_PREFERENCES

	def __init__(self):
		PluginClass.__init__(self)
		self._sessions = weakref.WeakSet()
		# A consent applies to one linked file in one notebook, never stored on disk.
		self._download_grants = weakref.WeakKeyDictionary()
		self._preview_caches = weakref.WeakKeyDictionary()
		self._trusted_decks = weakref.WeakKeyDictionary()
		self._active = None # weakref to the session with an open popup

	# -- coordination between windows (one active chain per plugin)

	def register(self, session):
		self._sessions.add(session)

	def unregister(self, session):
		self.release(session)
		self._sessions.discard(session)

	def claim(self, session):
		'''Make C{session} the only one with an open popup.
		@returns: False if another popup could not be closed (e.g. its
		save failed and it must stay open)'''
		other = self._active() if self._active is not None else None
		if other is not None and other is not session:
			if other.is_visible() and (other.branch_pinned() or not other.controller.request_close()):
				return False
		self._active = weakref.ref(session)
		return True

	def release(self, session):
		other = self._active() if self._active is not None else None
		if other is None or other is session:
			self._active = None

	def is_page_displayed(self, page, notebook):
		'''True if C{page} of C{notebook} is the current page of any Zim
		editor window (main window or secondary page window) - including
		the window that hosts the popup (self-reference).
		Pages of other notebooks with the same name do not count.'''
		for session in list(self._sessions):
			if session.notebook is not notebook:
				continue
			host_page = getattr(session.host, 'page', None)
			if host_page is not None and (host_page is page or host_page == page):
				return True
		return False

	def page_opened(self, page, opener):
		'''A host editor switched to C{page}: a popup elsewhere editing the
		same page closes (after saving) so the page is never edited in two
		places at once.'''
		for session in list(self._sessions):
			if session is opener or session.notebook is not opener.notebook \
					or not session.is_visible():
				continue
			for level in session.visible_levels():
				if level.target and level.target.path == page:
					level.controller.request_close()
					break


class HoverEditPageViewExtension(PageViewExtension):
	'''Attached by Zim to the PageView of the main window and of every
	secondary page window. Never attached to the preview's own PageView
	(that one is not registered with the PluginManager).'''

	def __init__(self, plugin, pageview):
		PageViewExtension.__init__(self, plugin, pageview)
		self.session = HoverSession(plugin, pageview, self.navigation)
		plugin.register(self.session)
		# A new window may have just opened the page another window's popup
		# is editing (its "page-changed" fired before this extension existed)
		page = getattr(pageview, 'page', None)
		if page is not None:
			plugin.page_opened(page, self.session)

	@action(_('Mark Stable Block…'), menuhints='insert')
	def hoveredit_mark_block(self):
		from .mark import mark_block
		session = self.session
		if not session or session._shutdown:
			return
		node = session._focus_level(session.window.get_focus())
		if node and node.editor.pageview:
			return node.insert_action('hoveredit_mark_block', node.target)
		return mark_block(session.host, lambda: self.session is session and not session._shutdown)

	@action(_('Page or Heading Link…'), accelerator='<Primary><Shift>H', menuhints='insert')
	def hoveredit_insert_link(self):
		from .picker import choose_link
		session = self.session
		if not session or session._shutdown:
			return
		node = session._focus_level(session.window.get_focus())
		if node and node.editor.pageview:
			return node.insert_action('hoveredit_insert_link', node.target)
		pv = session.host
		return choose_link(pv, lambda: self.session is session and not session._shutdown)

	@action(_('Prepare presentation…'), menuhints='tools:readonly')
	def hoveredit_prepare(self):
		if self.session and not self.session._shutdown:
			from .prepare import show_prepare
			return show_prepare(self.session)

	def teardown(self):
		# Called when the plugin is disabled: save first, rescue if needed
		session, self.session = self.session, None
		if session is not None:
			session.shutdown()
