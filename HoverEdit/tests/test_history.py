import unittest
from _env import load_plugin_module

history = load_plugin_module('history')


class TestHistory(unittest.TestCase):
    def test_limit_and_wrap(self):
        h = history.History()
        self.assertIsNone(h.destination(-1))
        for i in range(90):
            h.visit(str(i))
        self.assertEqual(len(h), 50)
        self.assertEqual(h.visits[0].name, '40')
        self.assertEqual(h.destination(1), 0)
        self.assertIsNone(h.destination(1, False))
        h.index = 0
        self.assertEqual(h.destination(-1), 49)
        self.assertIsNone(h.destination(-1, False))
        h.clear()
        self.assertEqual(h.index, -1)

    def test_anchors_and_consecutive_duplicates(self):
        h = history.History()
        h.visit('Page')
        h.remember(27)
        h.visit('Page')
        self.assertIsNone(h.destination(1))
        h.visit('Page','id')
        self.assertEqual(len(h), 2)
        self.assertEqual(h.visits[0].cursor, 27)

    def test_branch_from_middle(self):
        h = history.History()
        for name in ('A','B','C'):
            h.visit(name)
        h.index = h.destination(-1)
        h.visit('D')
        self.assertEqual([x.name for x in h.visits], ['A','B','D'])
        self.assertEqual(h.index, 2)
