"""Linked chapter titles and glossary terms set between kept text."""

import unittest

from klaryon.quality import Decision, _linked_terms
from klaryon.types import Block


def block(text, action="keep", reasons=("prose",), link_ratio=0.0):
    return Decision(Block(text, kind="paragraph", link_ratio=link_ratio, region="body"), action, reasons, ())


def link(text):
    return block(text, "drop", ("link_collection",), 1.0)


DESCRIPTION = "Learn how search engines find, read and rank the pages of your website."


class LinkedTermTest(unittest.TestCase):
    def test_chapter_titles_under_their_numbers_are_found(self):
        ds = []
        for n, title in enumerate(("How Search Engines Work", "SEO Basics", "Keyword Research", "Link Building")):
            ds += [block(f"/0{n + 1}", reasons=("context",)), link(title), block(DESCRIPTION)]
        self.assertEqual(_linked_terms(ds), [1, 4, 7, 10])

    def test_glossary_terms_are_found(self):
        ds = [block(DESCRIPTION)]
        for term in ("Backlinks:", "Keywords:", "SERPs:", "Outreach:"):
            ds += [link(term), block(DESCRIPTION)]
        self.assertEqual(_linked_terms(ds), [1, 3, 5, 7])

    def test_bylines_between_paragraphs_are_not(self):
        ds = [block(DESCRIPTION)]
        for name in ("Jane Smith", "Ali Kaya", "Maria Rossi", "Tom Brown"):
            ds += [link(name), block(DESCRIPTION)]
        self.assertEqual(_linked_terms(ds), [])


if __name__ == "__main__":
    unittest.main()
