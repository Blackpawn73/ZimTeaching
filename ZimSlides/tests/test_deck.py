# SPDX-License-Identifier: GPL-2.0-or-later
import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'zimslides'))
from deck import parse, DeckError, Position


def deck(text):
    return parse([(line, True, None) for line in text.splitlines()])


class TestDeck(unittest.TestCase):
    def test_title_and_boundaries(self):
        slides = deck('outside\nbegin slide: A\nFirst\nPAUSE\nSecond\nEND SLIDE\nnotes')
        self.assertEqual(slides[0].title, 'A')
        self.assertEqual(slides[0].parts, ((2,3),(4,5)))

    def test_heading(self):
        s = parse([('BEGIN SLIDE',True,None), ('Title',False,'Title'), ('Body',True,None), ('END SLIDE',True,None)])[0]
        self.assertEqual((s.title,s.parts), ('Title',((2,3),)))

    def test_unmatched(self):
        for text in ['END SLIDE','BEGIN SLIDE\nA','BEGIN SLIDE\nBEGIN SLIDE\nEND SLIDE','Just text']:
            with self.subTest(text=text), self.assertRaises(DeckError):
                deck(text)

    def test_empty(self):
        for body in [' ', 'PAUSE\nFirst', 'First\nPAUSE', 'First\nPAUSE\nPAUSE\nLast']:
            with self.subTest(body=body), self.assertRaises(DeckError):
                deck('BEGIN SLIDE\n'+body+'\nEND SLIDE')

    def test_quoted_and_inline(self):
        s = parse([('BEGIN SLIDE',True,None), ('PAUSE',False,None), ('END SLIDE',False,None),
                   ('The END SLIDE command',True,None), ('END SLIDE',True,None)])
        self.assertEqual(s[0].parts, ((1,4),))

    def test_last_without_newline(self):
        self.assertEqual(deck('BEGIN SLIDE\nಮಾದರಿ\nEND SLIDE')[0].parts, ((1,2),))

    def test_travel(self):
        slides = deck('BEGIN SLIDE\nA\nPAUSE\nB\nEND SLIDE\nnotes\nBEGIN SLIDE\nC\nEND SLIDE')
        p = Position(slides, 7)
        self.assertEqual(p.index,1)
        self.assertFalse(p.move('next'))
        for act, pos in [('prev',(0,1)), ('prev',(0,0)), ('next',(0,1)), ('next',(1,0)), ('first',(0,0)), ('last',(1,0))]:
            self.assertTrue(p.move(act))
            self.assertEqual((p.index,p.step),pos)
        self.assertEqual(Position(slides,5).index,0)


    def test_title_and_closing(self):
        slides = deck('BEGIN TITLE SLIDE: Counting photons\nSUBTITLE: Noise\nAUTHOR: Lecturer\nEND SLIDE\nBEGIN CLOSING SLIDE\nEND SLIDE')
        self.assertEqual((slides[0].kind,slides[0].title,slides[0].subtitle,slides[0].author),
                         ('title','Counting photons','Noise','Lecturer'))
        self.assertEqual((slides[1].kind,slides[1].title),('closing','Thank you'))
        self.assertEqual(deck('BEGIN TITLE\nTITLE: χ² and ΔE\nEND SLIDE')[0].title, 'χ² and ΔE')
        self.assertEqual(deck('BEGIN CLOSING: Discussion\nEND SLIDE')[0].title,'Discussion')

    def test_late_footnote(self):
        slide = deck('BEGIN SLIDE: Question\nPrompt\nFOOTNOTE: Setup\nPAUSE\nAnswer\nFOOTNOTE: Solution\nEND SLIDE')[0]
        self.assertEqual(slide.footnote(0),'Setup')
        self.assertEqual(slide.footnote(1),'Setup   •   Solution')

    def test_fields(self):
        slide = deck('BEGIN SLIDE\nTITLE: Outline\nHEADING: First\nText\nSUBHEADING: Below\nText\nEND SLIDE')[0]
        self.assertEqual(slide.title,'Outline')
        self.assertEqual([x.level for _,x in slide.directives if x],[2,3])
        for bad in ['BEGIN TITLE\nEND SLIDE','BEGIN SLIDE: X\nTITLE: Y\nEND SLIDE',
                    'BEGIN SLIDE: Example\nHEADING:\nEND SLIDE','BEGIN SLIDE\nQ\nPAUSE\nAUTHOR: A\nEND SLIDE']:
            with self.assertRaises(DeckError):
                deck(bad)

    def test_protected(self):
        s = parse([('BEGIN SLIDE: A',True,None), ('HEADING: example',False,None),
                   ('FOOTNOTE: example',False,None), ('END SLIDE',True,None)])
        self.assertFalse(s[0].directives)
        self.assertFalse(s[0].footnote(0))

    def test_independent_rows(self):
        for shape in [(2,), (1,1), (2,1), (1,2), (2,2)]:
            body = '\nRow\n'.join('\ncolumn\n'.join(['Content']*count) for count in shape)
            slide = deck('BEGIN SLIDE\n'+body+'\nEND SLIDE')[0]
            self.assertEqual(tuple(map(len,slide.rows)),shape)
        self.assertFalse(deck('BEGIN SLIDE\nText\nEND SLIDE')[0].rows)

    def test_bad_cells(self):
        for body in ['A\nROW\nB\nROW\nC', 'A\nCOLUMN\nB\nCOLUMN\nC',
                     'A\nROW\nB\nCOLUMN\nC\nCOLUMN\nD', 'COLUMN\nB', 'A\nROW',
                     'A\nCOLUMN\nROW\nB', 'A\nROW\nCAPTION: Empty',
                     'A\nCAPTION: B\nCAPTION: C', 'A\nCAPTION:']:
            with self.subTest(body=body), self.assertRaises(DeckError):
                deck('BEGIN SLIDE\n'+body+'\nEND SLIDE')

    def test_reveal_across_boundaries(self):
        for divider in ('ROW\nPAUSE','PAUSE\nROW'):
            s = deck('BEGIN SLIDE\nA\nCAPTION: First\n'+divider+
                     '\nB\nCAPTION: Second\nFOOTNOTE: Late\nEND SLIDE')[0]
            self.assertEqual(tuple(map(len,s.rows)),(1,1))
            self.assertEqual([(r[0].caption,r[0].caption_step) for r in s.rows],
                             [('First',0),('Second',1)])
            self.assertEqual([s.footnote(i) for i in [0,1]],['','Late'])

    def test_literal_markers(self):
        s = parse([('BEGIN SLIDE',True,None), ('COLUMN',False,None),
                   ('ROW',False,None), ('CAPTION: example',False,None),
                   ('A column of data',True,None), ('END SLIDE',True,None)])[0]
        self.assertFalse(s.rows)
        self.assertFalse(s.directives)

    def test_scheme(self):
        for name in ('Grey','Classic','Custom'):
            src = 'scheme: '+name.upper()+'\nBEGIN SLIDE: ΔE (eV)\nμm\nEND SLIDE\nBEGIN CLOSING\nEND SLIDE'
            first, last = deck(src)
            self.assertEqual((first.scheme,last.scheme),(name,name))
            self.assertEqual(first.title,'ΔE (eV)')
            self.assertEqual(first.parts,((2,3),))

    def test_scheme_scope(self):
        slide = parse([('SCHEME: Grey',False,None), ('BEGIN SLIDE',True,None),
                       ('SCHEME: Classic',True,None), ('END SLIDE',True,None),
                       ('SCHEME: Grey',True,None)])[0]
        self.assertEqual(slide.scheme,'')
        self.assertEqual(slide.parts,((2,3),))
        for bad in ['SCHEME:','SCHEME: Coral','SCHEME: Grey\nSCHEME: Classic']:
            with self.subTest(bad=bad), self.assertRaises(DeckError):
                deck(bad+'\nBEGIN SLIDE\nBody\nEND SLIDE')

    def test_lecture_typography(self):
        slides = deck('SCHEME: Grey\nHeading Font: Georgia, 34 pt\nSubtitle Font: Segoe UI\n'
                      'BODY FONT: , 21\noutline: collapsed\nBEGIN SLIDE\nBody\nEND SLIDE\nBEGIN CLOSING\nEND SLIDE')
        self.assertEqual(slides[0].options,slides[1].options)
        self.assertEqual(dict(slides[0].options), dict(heading=('Georgia',34),subtitle=('Segoe UI',None),
                                                     body=('',21),outline='Collapsed'))
        self.assertEqual(dict(deck('OUTLINE: Expanded\nBODY FONT: Sans, 0\nBEGIN SLIDE\nA\nEND SLIDE')[0].options),
                         dict(body=('Sans',0),outline='Expanded'))

    def test_bad_font_and_outline(self):
        for bad in ['OUTLINE: other','BODY FONT:', 'HEADING FONT: Serif, 97',
                    'SUBTITLE FONT: Sans, -2','BODY FONT: A, 12px','BODY FONT: A\nBODY FONT: B',
                    'OUTLINE: collapsed\nOUTLINE: expanded']:
            with self.subTest(bad=bad), self.assertRaises(DeckError):
                deck(bad+'\nBEGIN SLIDE\nQuestion\nEND SLIDE')

    def test_typography_protected(self):
        slide = parse([('HEADING FONT: Serif, 30',False,None), ('OUTLINE: Expanded',False,None),
                       ('BEGIN SLIDE',True,None), ('BODY FONT: Sans',True,None),
                       ('OUTLINE: collapsed',True,None), ('END SLIDE',True,None)])[0]
        self.assertEqual(slide.options,())
        self.assertEqual(slide.parts,((3,5),))

    def test_jump_stack(self):
        p = Position(deck('BEGIN SLIDE: A\nQ\nPAUSE\nAnswer\nEND SLIDE\nBEGIN CLOSING\nEND SLIDE'),0)
        self.assertFalse(p.back())
        self.assertTrue(p.move('next'))
        for target in (-1,0,2):
            self.assertFalse(p.jump(target))
        self.assertTrue(p.jump(1))
        self.assertEqual((p.index,p.step),(1,0))
        self.assertTrue(p.back())
        self.assertEqual((p.index,p.step),(0,1))
        self.assertFalse(p.back())


if __name__ == '__main__':
    unittest.main()
