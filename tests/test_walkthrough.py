"""Exercise the documented example so that the explanation stays accurate."""
from pathlib import Path
import re
import unittest

from klaryon import filter_document


class WalkthroughTests(unittest.TestCase):
    def test_example_in_guide(self):
        root = Path(__file__).resolve().parents[1]
        doc = (root / "docs/walkthrough.md").read_text(encoding="utf-8")
        html = re.search(r"\x60{3}html\n(.*?)\n\x60{3}", doc, re.DOTALL).group(1)
        combined = filter_document(html, input_format="html")
        baseline = filter_document(html, input_format="html", mode="baseline")
        self.assertEqual([d.action for d in combined.decisions],
                         ["drop", "keep", "keep", "drop", "review"])
        self.assertEqual([d.action for d in baseline.decisions],
                         ["drop", "drop", "keep", "drop", "keep"])
        self.assertEqual(combined.text, "Methods\n\nWe weighed each sample before the next reading.")
