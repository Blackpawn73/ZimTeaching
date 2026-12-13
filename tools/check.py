"""Fast, offline checks. The GTK checks run separately on isolated displays."""
from pathlib import Path
import subprocess
import sys
import unittest

root = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/'ZimFold'/'zimfold'))
import outline


class OutlineTests(unittest.TestCase):
    def test_branches(self):
        items=outline.branches([(0,0,'A'),(1,1,'B'),(2,2,'C'),(4,1,'D')])
        self.assertEqual([(i.line,i.end) for i in items],[(0,3),(1,3)])
        self.assertEqual(list(outline.visible(items,{0})),items[:1])

    def test_title(self):
        items=outline.sections([(0,1,'Page'),(1,2,'A'),(3,2,'B')],5)
        self.assertEqual([x.title for x in outline.all_folds(items)],['A','B'])
        self.assertEqual(outline.containing(items,3).title,'B')


if __name__=='__main__':
    subprocess.run([sys.executable,'tests/test_deck.py'],cwd=root/'ZimSlides',check=True)
    subprocess.run([sys.executable,'-m','unittest','test_prefs','test_controller','test_history'],
                   cwd=root/'HoverEdit'/'tests',check=True)
    unittest.main()
