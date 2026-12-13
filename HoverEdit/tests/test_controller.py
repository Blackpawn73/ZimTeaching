'''State machine tests with a fake clock and a fake view.

These cover the interaction logic of the specification cases that do
not depend on GTK rendering: rapid pointer movement, leaving before the
delay, moving into the popup, dismissal grace period, editing mode,
save failure, shutdown, repeated open/close.
'''

import gc
import unittest
import weakref

from _env import load_plugin_module

controller = load_plugin_module('controller')
prefs = load_plugin_module('prefs')

HoverController = controller.HoverController
IDLE, HOVER_PENDING, PREVIEW, EDITING, CLOSING = (
	controller.IDLE, controller.HOVER_PENDING, controller.PREVIEW,
	controller.EDITING, controller.CLOSING)


class FakeClock(object):

	def __init__(self):
		self.now = 0
		self._timers = {}
		self._next = 1

	def timeout_add(self, ms, callback):
		sid = self._next
		self._next += 1
		self._timers[sid] = (self.now + ms, callback)
		return sid

	def source_remove(self, sid):
		self._timers.pop(sid, None)

	def advance(self, ms):
		end = self.now + ms
		while True:
			due = [(t, sid) for sid, (t, cb) in self._timers.items() if t <= end]
			if not due:
				break
			t, sid = min(due)
			self.now = t
			_, cb = self._timers.pop(sid)
			if cb():
				self._timers[sid] = (self.now + 1, cb) # not used by plugin
		self.now = end

	@property
	def pending(self):
		return len(self._timers)


class FakeView(object):

	def __init__(self):
		self.visible = False
		self.shown = []
		self.hidden = 0
		self.saves = 0
		self.modified = False
		self.save_ok = True
		self.save_hook = None
		self.show_ok = True
		self.show_raises = False
		self.pointer_in = False
		self.pointer_link = None
		self.failures = 0
		self.rescued = 0
		self.states = []

	def show(self, href):
		if self.show_raises:
			raise RuntimeError('boom')
		if not self.show_ok:
			return False
		self.shown.append(href)
		self.visible = True
		return True

	def hide(self):
		self.visible = False
		self.hidden += 1

	def is_visible(self):
		return self.visible

	def save(self):
		self.saves += 1
		if self.save_hook:
			self.save_hook()
		if not self.modified:
			return True
		if self.save_ok:
			self.modified = False
			return True
		return False

	def pointer_in_popup(self):
		return self.pointer_in

	def pointer_over_link(self, href):
		return self.pointer_link == href

	def report_save_failure(self):
		self.failures += 1

	def rescue(self):
		self.rescued += 1

	def state_changed(self, state):
		self.states.append(state)


class Base(unittest.TestCase):

	def setUp(self):
		self.clock = FakeClock()
		self.view = FakeView()
		self.prefs = dict(prefs.DEFAULTS)
		self.c = HoverController(self.view, self.clock, lambda: prefs.read_settings(self.prefs))

	def hover(self, href, ms=None, **kw):
		'''Pointer enters link and stays there'''
		self.view.pointer_link = href
		self.c.link_enter(href, **kw)
		if ms is not None:
			self.clock.advance(ms)

	def leave(self):
		self.view.pointer_link = None
		self.c.link_leave()

	def open_preview(self, href='A'):
		self.hover(href, 400)
		self.assertEqual(self.c.state, PREVIEW)


class TestActivation(Base):

	def test_shows_after_delay(self):
		self.hover('A', 399)
		self.assertEqual(self.c.state, HOVER_PENDING)
		self.assertEqual(self.view.shown, [])
		self.clock.advance(1)
		self.assertEqual(self.view.shown, ['A'])
		self.assertEqual(self.c.state, PREVIEW)

	def test_configurable_delay(self):
		self.prefs['hover_delay_ms'] = 1000
		self.hover('A', 999)
		self.assertEqual(self.view.shown, [])
		self.clock.advance(1)
		self.assertEqual(self.view.shown, ['A'])

	def test_case2_leave_before_delay_cancels(self):
		self.hover('A', 300)
		self.leave()
		self.clock.advance(5000)
		self.assertEqual(self.view.shown, [])
		self.assertEqual(self.c.state, IDLE)
		self.assertEqual(self.clock.pending, 0)

	def test_case1_rapid_movement_across_links(self):
		for i in range(50):
			href = 'L%i' % i
			self.hover(href, 30)
			self.leave()
		self.assertEqual(self.view.shown, [])
		self.assertEqual(self.c.state, IDLE)
		self.hover('Final', 400)
		self.assertEqual(self.view.shown, ['Final'])
		self.assertEqual(self.clock.pending, 0)

	def test_link_to_link_without_leave_restarts_delay(self):
		self.hover('A', 300)
		self.hover('B', 300)
		self.assertEqual(self.view.shown, [])
		self.clock.advance(100)
		self.assertEqual(self.view.shown, ['B'])

	def test_no_preview_while_mouse_button_down(self):
		self.hover('A', 1000, buttons=True)
		self.assertEqual(self.view.shown, [])
		self.assertEqual(self.c.state, IDLE)

	def test_disabled(self):
		self.prefs['enable_previews'] = False
		self.hover('A', 1000)
		self.assertEqual(self.view.shown, [])

	def test_disabled_during_pending(self):
		self.hover('A', 200)
		self.prefs['enable_previews'] = False
		self.clock.advance(300)
		self.assertEqual(self.view.shown, [])
		self.assertEqual(self.c.state, IDLE)

	def test_require_ctrl(self):
		self.prefs['require_ctrl'] = True
		self.hover('A', 1000)
		self.assertEqual(self.view.shown, [])
		self.c.ctrl_pressed() # Ctrl pressed while still on the link
		self.clock.advance(400)
		self.assertEqual(self.view.shown, ['A'])

	def test_require_ctrl_held_on_enter(self):
		self.prefs['require_ctrl'] = True
		self.hover('A', 400, ctrl=True)
		self.assertEqual(self.view.shown, ['A'])

	def test_ctrl_after_leaving_does_nothing(self):
		self.prefs['require_ctrl'] = True
		self.hover('A', 100)
		self.leave()
		self.c.ctrl_pressed()
		self.clock.advance(1000)
		self.assertEqual(self.view.shown, [])

	def test_show_failure_returns_to_idle(self):
		self.view.show_ok = False
		self.hover('A', 400)
		self.assertEqual(self.c.state, IDLE)

	def test_show_exception_is_contained(self):
		self.view.show_raises = True
		self.hover('A', 400)
		self.assertEqual(self.c.state, IDLE)
		self.view.show_raises = False
		self.leave()
		self.hover('A', 400)
		self.assertEqual(self.view.shown, ['A'])

	def test_pointer_gone_while_loading_starts_dismiss(self):
		self.view.pointer_link = None
		self.c.link_enter('A')
		self.clock.advance(400) # shows, but pointer is neither on link nor popup
		self.assertEqual(self.c.state, PREVIEW)
		self.clock.advance(500)
		self.assertFalse(self.view.visible)
		self.assertEqual(self.c.state, IDLE)


class TestPreviewAndDismissal(Base):

	def test_same_link_does_not_reopen(self):
		self.open_preview('A')
		for i in range(10):
			self.leave()
			self.clock.advance(100)
			self.hover('A', 1000)
		self.assertEqual(self.view.shown, ['A'])
		self.assertTrue(self.view.visible)

	def test_case3_move_from_link_into_popup(self):
		self.open_preview('A')
		self.leave() # pointer crosses text towards popup
		self.clock.advance(200)
		self.view.pointer_in = True
		self.c.popup_enter()
		self.clock.advance(5000)
		self.assertTrue(self.view.visible)
		self.assertEqual(self.c.state, PREVIEW)

	def test_dismiss_after_grace_period(self):
		self.open_preview('A')
		self.leave()
		self.clock.advance(499)
		self.assertTrue(self.view.visible)
		self.clock.advance(1)
		self.assertFalse(self.view.visible)
		self.assertEqual(self.c.state, IDLE)
		self.assertEqual(self.clock.pending, 0)

	def test_configurable_grace_period(self):
		self.prefs['dismiss_delay_ms'] = 2000
		self.open_preview('A')
		self.leave()
		self.clock.advance(1999)
		self.assertTrue(self.view.visible)
		self.clock.advance(1)
		self.assertFalse(self.view.visible)

	def test_dismiss_timer_checks_pointer_geometry(self):
		# A missed enter event must not close the popup under the pointer
		self.open_preview('A')
		self.leave()
		self.view.pointer_in = True
		self.clock.advance(1000)
		self.assertTrue(self.view.visible)
		self.view.pointer_in = False
		self.c.popup_leave()
		self.clock.advance(500)
		self.assertFalse(self.view.visible)

	def test_leave_popup_closes_unedited_preview(self):
		self.open_preview('A')
		self.leave()
		self.c.popup_enter()
		self.view.pointer_in = True
		self.clock.advance(1000)
		self.view.pointer_in = False
		self.c.popup_leave()
		self.clock.advance(500)
		self.assertFalse(self.view.visible)
		self.assertEqual(self.view.saves, 1) # close() always runs save()

	def test_hover_other_link_replaces_preview(self):
		self.open_preview('A')
		self.leave()
		self.hover('B', 100)
		self.assertEqual(self.c.state, HOVER_PENDING)
		self.assertTrue(self.view.visible) # old preview stays meanwhile
		self.clock.advance(300)
		self.assertEqual(self.view.shown, ['A', 'B'])
		self.assertEqual(self.c.current, 'B')
		self.assertEqual(self.c.state, PREVIEW)

	def test_abandon_replacement_returns_to_preview_with_dismiss(self):
		self.open_preview('A')
		self.leave()
		self.hover('B', 100)
		self.leave()
		self.assertEqual(self.c.state, PREVIEW)
		self.clock.advance(500)
		self.assertFalse(self.view.visible)

	def test_host_interaction_closes_preview(self):
		self.open_preview('A')
		self.c.host_interaction() # click / typing / scroll in host
		self.assertFalse(self.view.visible)
		self.assertEqual(self.c.state, IDLE)

	def test_focus_moving_elsewhere_closes_preview(self):
		self.open_preview('A')
		self.c.focus_left_popup()
		self.assertFalse(self.view.visible)
		self.assertEqual(self.c.state, IDLE)

	def test_focus_moving_elsewhere_cancels_pending(self):
		self.hover('A', 100)
		self.c.focus_left_popup()
		self.clock.advance(1000)
		self.assertEqual(self.view.shown, [])

	def test_host_interaction_cancels_pending(self):
		self.hover('A', 200)
		self.c.host_interaction()
		self.clock.advance(1000)
		self.assertEqual(self.view.shown, [])
		self.assertEqual(self.c.state, IDLE)

	def test_case18_click_on_link_does_not_get_blocked(self):
		# Clicking a link: host gets a button press. The controller only
		# cancels / closes; it never claims the event (session returns
		# False), so Zim's normal link navigation proceeds.
		self.hover('A', 200)
		self.c.host_interaction()
		self.assertEqual(self.c.state, IDLE)


class TestEditing(Base):

	def edit(self):
		self.open_preview('A')
		self.c.popup_activated()
		self.assertEqual(self.c.state, EDITING)
		self.view.modified = True

	def test_editing_survives_pointer_movement(self):
		self.edit()
		self.leave()
		self.c.popup_leave()
		self.c.host_leave()
		self.clock.advance(60000)
		self.assertTrue(self.view.visible)
		self.assertEqual(self.c.state, EDITING)

	def test_editing_ignores_hover_and_host_interaction(self):
		self.edit()
		self.hover('B', 5000)
		self.c.host_interaction()
		self.assertEqual(self.view.shown, ['A'])
		self.assertEqual(self.c.state, EDITING)

	def test_escape_saves_then_closes(self):
		self.edit()
		self.assertTrue(self.c.request_close())
		self.assertEqual(self.view.saves, 1)
		self.assertFalse(self.view.modified)
		self.assertFalse(self.view.visible)
		self.assertEqual(self.c.state, IDLE)

	def test_focus_left_popup_closes(self):
		self.edit()
		self.c.focus_left_popup()
		self.assertFalse(self.view.visible)
		self.assertEqual(self.view.saves, 1)

	def test_case14_save_failure_keeps_editor_open(self):
		self.edit()
		self.view.save_ok = False
		self.assertFalse(self.c.request_close())
		self.assertTrue(self.view.visible)
		self.assertTrue(self.view.modified)
		self.assertEqual(self.c.state, EDITING)
		self.assertEqual(self.view.failures, 1)
		self.c.focus_left_popup()
		self.assertTrue(self.view.visible)
		self.assertEqual(self.view.failures, 2)
		# problem fixed -> next close works
		self.view.save_ok = True
		self.assertTrue(self.c.request_close())
		self.assertFalse(self.view.visible)
		self.assertFalse(self.view.modified)

	def test_events_during_save_are_ignored(self):
		# save() may run a modal dialog (nested main loop)
		self.edit()

		def nested_events():
			self.assertEqual(self.c.state, CLOSING)
			self.c.link_enter('B')
			self.c.popup_activated()
			self.c.host_interaction()
			self.c.request_close()
			self.clock.advance(5000)

		self.view.save_hook = nested_events
		self.assertTrue(self.c.request_close())
		self.assertEqual(self.view.shown, ['A'])
		self.assertEqual(self.view.saves, 1)
		self.assertEqual(self.c.state, IDLE)

	def test_popup_closed_externally_saves(self):
		self.edit()
		self.view.visible = False # e.g. GTK unmapped the popover
		self.c.popup_closed_externally()
		self.assertEqual(self.view.saves, 1)
		self.assertFalse(self.view.modified)
		self.assertEqual(self.c.state, IDLE)

	def test_activation_only_when_visible(self):
		self.hover('A', 100)
		self.c.popup_activated()
		self.assertEqual(self.c.state, HOVER_PENDING)


class TestShutdownAndLifecycle(Base):

	def test_case12_shutdown_saves(self):
		self.open_preview('A')
		self.c.popup_activated()
		self.view.modified = True
		self.assertTrue(self.c.shutdown())
		self.assertFalse(self.view.modified)
		self.assertFalse(self.view.visible)
		self.assertEqual(self.view.rescued, 0)

	def test_case11_shutdown_with_failed_save_rescues(self):
		self.open_preview('A')
		self.c.popup_activated()
		self.view.modified = True
		self.view.save_ok = False
		self.assertFalse(self.c.shutdown())
		self.assertEqual(self.view.rescued, 1)
		self.assertFalse(self.view.visible)
		self.assertTrue(self.view.modified) # still in memory, never discarded

	def test_no_events_after_shutdown(self):
		self.c.shutdown()
		self.hover('A', 1000)
		self.assertEqual(self.view.shown, [])
		self.assertEqual(self.clock.pending, 0)

	def test_shutdown_cancels_timers(self):
		self.hover('A', 100)
		self.assertEqual(self.clock.pending, 1)
		self.c.shutdown()
		self.assertEqual(self.clock.pending, 0)

	def test_case15_repeated_open_close_has_no_leftovers(self):
		for i in range(1000):
			href = 'P%i' % (i % 7)
			self.hover(href, 400)
			self.assertEqual(self.c.state, PREVIEW)
			if i % 3 == 0:
				self.c.popup_activated()
				self.view.modified = True
				self.c.request_close()
			else:
				self.leave()
				self.clock.advance(500)
			self.assertEqual(self.c.state, IDLE)
			self.assertEqual(self.clock.pending, 0)
		self.assertEqual(len(self.view.shown), 1000)
		self.assertEqual(self.view.hidden, 1000)
		self.assertFalse(self.view.modified)

	def test_controller_holds_no_reference_cycle_to_view(self):
		view = FakeView()
		c = HoverController(view, self.clock, lambda: prefs.read_settings({}))
		ref = weakref.ref(c)
		c.link_enter('A')
		self.clock.advance(400)
		c.request_close()
		del c
		gc.collect()
		self.assertIsNone(ref())

	def test_state_change_notifications(self):
		self.open_preview('A')
		self.c.popup_activated()
		self.c.request_close()
		self.assertEqual(self.view.states, [HOVER_PENDING, PREVIEW, EDITING, CLOSING, IDLE])


if __name__ == '__main__':
	unittest.main()
