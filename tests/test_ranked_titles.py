"""Numbered "title" headings that open the sections of a ranked guide."""

import unittest

from klaryon.quality import Decision, _repeated_titles
from klaryon.types import ArticleMark, Block

MARK = ArticleMark(scope=1)


def block(text, kind):
    return Block(text, kind=kind, region="article", article=MARK)


def guide(titles):
    ds = []
    for title in titles:
        ds.append(Decision(block(title, "heading"), "review", ("article_title",), ()))
        ds.append(Decision(block("View fullsize", "paragraph"), "review", ("article_caption",), ()))
        ds.append(Decision(block("These earbuds give long battery life and good noise cancelling.", "paragraph"),
                           "keep", ("prose",), ()))
    return ds


class RankedTitleTest(unittest.TestCase):
    def test_numbered_titles_in_order_are_sections(self):
        ds = guide(["1. Best cheap earbuds", "2. Runner-up earbuds", "3. Best sounding earbuds"])
        self.assertEqual(_repeated_titles(ds), [0, 3, 6])

    def test_unnumbered_or_unordered_titles_stay(self):
        self.assertEqual(_repeated_titles(guide(["Inflation", "Supply chains", "Forecast"])), [])
        self.assertEqual(_repeated_titles(guide(["1. One", "3. Three", "2. Two"])), [])

    def test_two_titles_are_not_enough(self):
        self.assertEqual(_repeated_titles(guide(["1. Best cheap earbuds", "2. Runner-up earbuds"])), [])


if __name__ == "__main__":
    unittest.main()
