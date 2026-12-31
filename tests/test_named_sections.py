"""Linked section headings named in the table of contents, and linked entry lists."""

import unittest

from klaryon.quality import Decision, _linked_entries, _toc_headings
from klaryon.types import Block


def d(text, action, reasons, kind="paragraph", region="article", link_ratio=0.0):
    return Decision(Block(text, kind=kind, link_ratio=link_ratio, region=region), action, reasons, ())


TOC = [d("About this series", "drop", ("navigation",), "list", "nav", 1.0),
       d("What you'll learn", "drop", ("navigation",), "list", "nav", 1.0)]
PROSE = "In this guide series you will gain hands-on experience with containers on your own machine."


class TocHeadingTest(unittest.TestCase):
    def test_a_linked_heading_named_in_the_contents_is_found(self):
        ds = TOC + [d("About this series", "review", ("linked_structure",), "heading", link_ratio=1.0),
                    d(PROSE, "keep", ("prose",))]
        self.assertEqual(_toc_headings(ds), [2])

    def test_a_linked_heading_missing_from_the_contents_is_not(self):
        ds = TOC + [d("Related stories", "review", ("linked_structure",), "heading", link_ratio=1.0),
                    d(PROSE, "keep", ("prose",))]
        self.assertEqual(_toc_headings(ds), [])


def entry(title, text):
    return [d(title, "review", ("linked_structure",), "list", link_ratio=1.0),
            d(text, "review", ("detached_from_body",), "list")]


class LinkedEntryTest(unittest.TestCase):
    def test_three_titles_with_descriptions_are_found(self):
        ds = [d("Modules", "keep", ("structured",), "heading")]
        for n in range(3):
            ds += entry(f"Module {n}", f"This concept page will teach you part {n} of the series.")
        self.assertEqual(_linked_entries(ds), list(range(1, 7)))

    def test_quoted_comments_under_links_are_not(self):
        ds = [d("Shop by need", "keep", ("structured",), "heading")]
        for n in range(3):
            ds += entry(f"Machine {n}", f'"Best purchase I have made in a long time, number {n}."')
        self.assertEqual(_linked_entries(ds), [])


if __name__ == "__main__":
    unittest.main()
