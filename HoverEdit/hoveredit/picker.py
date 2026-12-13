# SPDX-License-Identifier: GPL-2.0-or-later
"""Insert native links to pages, headings or marked blocks."""
from collections import Counter
import re
import logging
from gi.repository import Gtk, Gdk, Pango
from .headings import rows
from .icons import button, glyph
from .catalog import Catalog, normal
from zim.notebook import Path
from .resolver import resolve_target, KIND_PAGE

INLINE = 8
PREFIX = '↳ '

logger = logging.getLogger('zim.plugins.hoveredit')


def result_row(level, title, base, anchor, duplicate, stable, page):
	kind = ('H%d' % level) if level else 'Block'
	label = title + ('  (first match)' if duplicate else '')
	# Keep a short, plain native link label even for a long marked paragraph.
	text = title if level else re.sub(r'[|\[\]{}]', '', ' '.join(title.split())).strip()
	if not level and len(text) > 60:
		text = text[:57].rstrip() + '…'
	return kind, label, base + '#' + anchor, text or anchor, page, stable


def page_matches(nb, source, query):
	query = query.strip()
	if query.startswith('+'):
		query = source.name + ':' + query[1:]
	query = query.lstrip(':')
	if not query:
		return [source]
	seen = {}
	for p in nb.pages.match_all_pages_by_words(query.split()[:8], limit=40):
		if p.hascontent:
			seen[p.name] = p
	if len(query.split()) == 1:
		for p in nb.pages.match_all_pages(query, limit=30):
			if p.hascontent:
				seen[p.name] = p
	q = query.casefold()
	return sorted(seen.values(), key=lambda p: (p.name.casefold() != q,
		p.basename.casefold() != q, not p.basename.casefold().startswith(q),
		len(p.name), p.name.casefold()))[:30]


class LinkPicker(Gtk.Dialog):
	def __init__(self, pv, allow_inline=True):
		Gtk.Dialog.__init__(self, title='Page or Heading Link', transient_for=pv.get_toplevel(),
			modal=True, destroy_with_parent=True)
		self.nb, self.source = pv.notebook, pv.page
		self.cache = {}
		self.catalog = None
		self.link_cache = {}
		self._updating = False
		self._picked = False
		self.connect('destroy', self._closed)
		self.set_default_size(650, 435)
		self.set_icon(glyph(self, 'inline'))
		self.add_button('_Cancel', Gtk.ResponseType.CANCEL)
		self.inline = self.add_button('Insert in_line', INLINE)
		button('inline', self.inline)
		self.allow_inline = allow_inline
		if not allow_inline:
			self.inline.set_no_show_all(True)
			self.inline.hide()
		self.inline.set_tooltip_text('Show an excerpt below its source link (Ctrl+Enter)')
		self.ok = self.add_button('_Insert link', Gtk.ResponseType.OK)
		self.set_default_response(Gtk.ResponseType.OK)
		box = self.get_content_area()
		box.set_border_width(14)
		box.set_spacing(9)
		self.query = Gtk.Entry()
		self.query.set_placeholder_text('Search pages, headings and marked blocks')
		self.query.set_icon_from_pixbuf(Gtk.EntryIconPosition.PRIMARY, glyph(self.query, 'search'))
		box.pack_start(self.query, False, False, 0)
		self.store = Gtk.ListStore(str, str, str, str, str, bool)
		self.view = Gtk.TreeView(model=self.store)
		self.view.set_headers_visible(False)
		self.view.set_enable_search(False)
		self.view.set_activate_on_single_click(False)
		for idx in (0,1,4):
			cell = Gtk.CellRendererText()
			cell.set_property('ypad', 6)
			if idx != 0:
				cell.set_property('ellipsize', Pango.EllipsizeMode.END)
			if idx == 4:
				cell.set_property('ellipsize', Pango.EllipsizeMode.START)
				cell.set_property('scale', 0.9)
			column = Gtk.TreeViewColumn('', cell, text=idx)
			if idx == 4:
				column.set_sizing(Gtk.TreeViewColumnSizing.FIXED)
				column.set_fixed_width(208)
				self.page_column = column
			column.set_expand(idx == 1)
			self.view.append_column(column)
		scroller = Gtk.ScrolledWindow()
		scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
		scroller.set_shadow_type(Gtk.ShadowType.IN)
		scroller.add(self.view)
		box.pack_start(scroller, True, True, 0)
		self.hint = Gtk.Label(xalign=0)
		self.hint.set_line_wrap(True)
		box.pack_start(self.hint,False,False,0)
		self.link = Gtk.Label(xalign=0)
		self.link.set_ellipsize(Pango.EllipsizeMode.MIDDLE)
		self.link.get_style_context().add_class('dim-label')
		box.pack_start(self.link,False,False,0)
		self.view.get_selection().connect('changed', self._preview)
		self.view.connect('row-activated', lambda *a: self._activate())
		self.query.connect('changed', self.refresh)
		self.query.connect('activate', self._activate)
		self.query.connect('key-press-event', self.on_key)
		self.view.connect('key-press-event', self.on_key)
		self.refresh()

	def selected(self):
		model, it = self.view.get_selection().get_selected()
		return model[it] if it is not None else None

	def _preview(self, *args):
		row = self.selected()
		if row is not None and not self._updating:
			self._picked = True
		self.inline.set_sensitive(row is not None)
		self.ok.set_sensitive(row is not None)
		self.link.set_text((('Stable ID   ·   ' if row[5] else '') + row[2]) if row is not None else '')

	def _activate(self, *args):
		if self.selected() is not None:
			self.response(Gtk.ResponseType.OK)

	def on_key(self, widget, event):
		key = event.keyval
		row = self.selected()
		if key in (Gdk.KEY_Return, Gdk.KEY_KP_Enter) and event.state & Gdk.ModifierType.CONTROL_MASK:
			if row is not None:
				self.response(INLINE if self.allow_inline else Gtk.ResponseType.OK)
			return True
		if key == Gdk.KEY_Escape:
			self.response(Gtk.ResponseType.CANCEL)
			return True
		if key in (Gdk.KEY_Up,Gdk.KEY_Down) and row is not None:
			index = row.path.get_indices()[0] + (1 if key == Gdk.KEY_Down else -1)
			self.view.set_cursor((max(0, min(len(self.store)-1, index)),))
			return True
		if key == Gdk.KEY_Tab and row is not None and row[0] == 'Page':
			self.query.set_text(row[1] + '#')
			self.query.grab_focus()
			self.query.set_position(-1)
			return True
		if key == Gdk.KEY_BackSpace and widget is self.query and self.query.get_text().endswith('#'):
			self.query.set_text(self.query.get_text()[:-1])
			self.query.set_position(-1)
			return True
		return False

	def _closed(self, *args):
		if self.catalog is not None:
			self.catalog.close()

	def _more(self):
		query = self.query.get_text()
		if query.strip() and ('#' not in query or query.startswith(('##', '@@'))):
			self.refresh(keep=True)

	def _base(self, name):
		if name not in self.link_cache:
			self.link_cache[name] = self.nb.pages.create_link(self.source, Path(name)).to_wiki_link()
		return self.link_cache[name]

	def _search(self, query, only, stable_only):
		query = query.strip()
		if self.catalog is None:
			self.catalog = Catalog(self.nb, self.source, self._more)
		cat = self.catalog
		result = []
		if not only and not stable_only:
			for p in page_matches(self.nb, self.source, query):
				rank = 0 if normal(query) in (normal(p.name),normal(p.basename)) else 1.5
				result.append((rank, 'Page', p.name, self._base(p.name), p.basename, '', False))
		for rank, _, _, _, name, level, title, anchor, duplicate, stable in cat.search(
				query, self.source.name, only, stable_only=stable_only):
			base = '' if name == self.source.name else self._base(name)
			result.append((rank,) + result_row(level, title, base, anchor, duplicate, stable, name))
		result.sort(key=lambda r: r[0])
		for row in result:
			self.store.append(row[1:])
		if not cat.done:
			return 'Searching…  %d of %d pages' % (len(cat.data)+cat.failed, cat.total)
		if cat.failed:
			return 'Could not read %d page(s). Showing available results.' % cat.failed
		if not result:
			return 'No matching stable IDs.' if stable_only else 'No matching results.'
		return 'Enter for link   ·   Ctrl+Enter for inline   ·   @@ stable IDs   ·   ## headings'

	def refresh(self, *args, keep=False):
		if not keep:
			self._picked = False
		selection = self.selected()
		target = selection[2] if keep and self._picked and selection is not None else None
		self._updating = True
		self.store.clear()
		self._preview()
		query = self.query.get_text()
		prefix, sep, part = query.partition('#')
		only = query.startswith('##')
		stable_only = query.startswith('@@')
		self.page_column.set_visible(bool(query.strip()) and (not sep or only or stable_only))
		try:
			if not query.strip():
				self.store.append(('Page', self.source.name, self._base(self.source.name), self.source.basename, '', False))
				hint = '# this page   ·   ## headings   ·   @@ stable IDs   ·   Tab to browse a page'
			elif only or stable_only or not sep:
				hint = self._search(query[2:] if only or stable_only else query, only, stable_only)
			else:
				hint = self.headings(prefix.strip(), part.strip())
			self.hint.set_text(hint if self.allow_inline else hint.replace('   ·   Ctrl+Enter for inline', ''))
			if len(self.store):
				index = next((i for i,row in enumerate(self.store) if row[2]==target),0) if target else 0
				self.view.set_cursor((index,))
		except Exception:
			logger.exception('Could not complete a page or heading')
			self.hint.set_text('Could not read this page. Try its full name.')
		finally:
			self._updating = False

	def headings(self, prefix, part):
		if prefix not in self.cache:
			if not prefix:
				page = self.source
			else:
				# Tab supplies the full indexed path. A manually typed
				# short name is resolved relative to the source page.
				hit = resolve_target(self.nb,self.source,':' + prefix.lstrip(':')) if not prefix.startswith('+') else None
				if not hit or hit.kind != KIND_PAGE:
					hit = resolve_target(self.nb,self.source,prefix)
				if hit.kind != KIND_PAGE:
					return 'Choose a page first, then press Tab.'
				page = hit.page
			initial = list(rows(page))
			self.cache[prefix] = (page,initial)
		page, headings = self.cache[prefix]
		base = '' if page == self.source else self.nb.pages.create_link(self.source,page).to_wiki_link()
		counts = Counter(anchor for _,_,anchor,_ in headings)
		seen = set()
		words = part.casefold().replace('-', ' ').split()
		for level, title, anchor, stable in headings:
			if not anchor or anchor in seen:
				continue
			seen.add(anchor)
			if all(w in (title+' '+anchor).casefold() for w in words):
				self.store.append(result_row(level, title, base, anchor, counts[anchor] > 1, stable, ''))
		return '↑ ↓ to choose   ·   Enter for link   ·   Ctrl+Enter for inline' if len(self.store) else 'No matching headings or blocks on this page.'


def choose_link(pv, valid, allow_inline=True):
	"""Keep the destination fixed across the dialog and use selected text as a label."""
	page, tv = pv.page, pv.textview
	b = tv.get_buffer()
	def writable():
		return (valid() and pv.page is page and tv.get_buffer() is b and tv.get_editable()
			and not pv.readonly and not pv.notebook.readonly and not page.readonly)
	if not writable():
		return False
	bounds = b.get_selection_bounds()
	if bounds:
		start,end = bounds
		check = b.get_iter_at_line(start.get_line())
		b.iter_forward_past_bullet(check)
		if (start.get_line() != end.get_line() or '\ufffc' in start.get_slice(end)
				or start.compare(check) < 0 or not start.get_text(end).strip()):
			tv.error_bell()
			return False
	pos = [b.create_mark(None, it, True) for it in (bounds or (b.get_insert_iter(),))]
	dialog = None
	try:
		dialog = LinkPicker(pv, allow_inline=allow_inline)
		dialog.show_all()
		dialog.query.grab_focus()
		response = dialog.run()
		if response not in (Gtk.ResponseType.OK, INLINE) or not writable():
			return False
		row = dialog.selected()
		if row is None or any(mark.get_deleted() for mark in pos):
			return False
		href, text = row[2], row[3]
		start = b.get_iter_at_mark(pos[0])
		if response == INLINE:
			if not allow_inline:
				return False
			# Preserve any selection. Always use a plain paragraph, never
			# split the current line or replace existing text.
			if not start.ends_line():
				start.forward_to_line_end()
			with b.user_action:
				b.place_cursor(start)
				if not start.starts_line():
					b.insert_at_cursor('\n')
				b.set_editmode([])
				b.insert_at_cursor(PREFIX)
				b.insert_link_at_cursor(text, href)
				b.set_editmode([])
				b.insert_at_cursor('\n')
		elif len(pos) == 2:
			end = b.get_iter_at_mark(pos[1])
			if start.compare(end) >= 0 or start.get_line() != end.get_line():
				return False
			# Follow Zim's Insert Link text replacement so undo dirties the
			# buffer even when a save happened between insert and undo.
			label = start.get_text(end)
			with b.user_action:
				b.delete(start, end)
				b.place_cursor(start)
				b.insert_link_at_cursor(label, href)
		else:
			with b.user_action:
				b.place_cursor(start)
				b.insert_link_at_cursor(text, href)
		pv.scroll_cursor_on_screen()
		return True
	finally:
		for mark in pos:
			if not mark.get_deleted():
				b.delete_mark(mark)
		if dialog is not None:
			dialog.destroy()
		if writable():
			tv.grab_focus()
