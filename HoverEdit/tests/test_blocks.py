"""Use Zim's actual wiki parser to exercise persistent reference boundaries."""
import unittest
import _env

ZIM = _env.setup_zim()


@unittest.skipIf(ZIM is None, 'Zim not importable')
class BlockTests(unittest.TestCase):
    def index(self, body):
        from zim.formats.wiki import Parser
        return _env.load_plugin_module('blocks').BlockIndex(Parser().parse(body))

    def text(self, idx, name):
        return ''.join(t for k, t in idx.select(name) if k == 'T').strip()

    def test_explicit_and_implicit(self):
        idx = self.index('===== My **title** {{id: unchanged}} =====\nInside\n==== Sub ====\nSubtext\n===== End =====\nOutside\n')
        self.assertEqual(self.text(idx,'unchanged'), self.text(idx,'my-title'))
        self.assertIn('Subtext', self.text(idx,'unchanged'))
        self.assertNotIn('Outside', self.text(idx,'unchanged'))
        self.assertEqual(next(idx.rows()), (2,'My title','unchanged',True))

    def test_adjacent_id(self):
        idx = self.index('===== Original =====\n{{id: fixed}}\nContent.\n')
        self.assertEqual(next(idx.rows()), (2,'Original','fixed',True))
        self.assertIn('Original', self.text(idx,'fixed'))

    def test_next_line_id_is_not_section(self):
        idx = self.index('===== Original =====\nOne **line** {{id: fixed}}\nAnother.\n')
        self.assertEqual(self.text(idx,'fixed'), 'One line')
        self.assertEqual(list(idx.rows())[1], (0,'One line','fixed',True))

    def test_missing_and_duplicate(self):
        idx = self.index('One {{id: dup}}\nTwo {{id: dup}}\n')
        self.assertIsNone(idx.select('lost'))
        self.assertIsNone(idx.select('dup'))
        self.assertFalse(list(idx.rows()))

    def test_identical_marked_headings(self):
        idx = self.index('===== Noise {{id: first}} =====\nA\n===== Noise {{id: second}} =====\nB\n')
        self.assertEqual([r[2] for r in idx.rows()], ['first','second'])
        self.assertEqual(self.text(idx,'noise'), self.text(idx,'first'))
        self.assertTrue(self.text(idx,'second').endswith('B'))

    def test_no_shadow_link(self):
        idx = self.index('===== Noise {{id: first}} =====\nA\n===== Noise =====\nB\n')
        self.assertEqual([r[2] for r in idx.rows()], ['first'])

    def test_checkbox_and_child(self):
        idx = self.index('[ ] Parent {{id: task}}\n\t* Child {{id: sub}}\n* Next\n')
        self.assertEqual(self.text(idx,'task'), 'Parent')
        self.assertEqual(self.text(idx,'sub'), 'Child')
        self.assertEqual(idx.select('task')[1][1]['bullet'], 'unchecked-box')

    def test_ordered_list(self):
        idx = self.index('1. First\n2. Second {{id: choice}}\n3. Last\n')
        self.assertEqual(self.text(idx,'choice'), 'Second')
        self.assertEqual(idx.select('choice')[0], ('ol',{'start':'2'}))

    def test_verbatim(self):
        idx = self.index("'''\nFalse {{id: nope}}\n'''\nActual {{id: yes}}\n")
        self.assertIsNone(idx.select('nope'))
        self.assertEqual(self.text(idx,'yes'), 'Actual')

    def test_unicode_no_terminal_newline(self):
        idx = self.index('ಹೆಸರು {{id: stable}}')
        self.assertEqual(self.text(idx,'stable'), 'ಹೆಸರು')

    def test_media_in_paragraph(self):
        idx = self.index('Prev\nA {{./photo.png}} {{id: photo}}\nNext\n')
        self.assertEqual(self.text(idx,'photo'), 'A')
        self.assertTrue(any(k=='img' for k,v in idx.select('photo')))
