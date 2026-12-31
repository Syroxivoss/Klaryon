"""Linked titles of a listing whose entries were kept without them."""

import unittest

from klaryon.quality import Decision, _linked_titles
from klaryon.types import Block


def d(text, kind="paragraph", action="keep", reasons=("prose",), link=0.0, level=0, region="main"):
    return Decision(Block(text, kind=kind, region=region, link_ratio=link, level=level), action, reasons, ())


def title(text, level=2):
    return d(text, "heading", "review", ("linked_structure",), link=1.0, level=level)


TITLES = ("Going global through a scholars program", "A bridge grant for global learning",
          "Renewing a partnership for social good", "Two scholars and their journeys abroad")
TITLES_TR = ("Bursiyerler programıyla dünyaya açılmak", "Küresel öğrenme için bir köprü hibesi",
             "Toplumsal fayda için ortaklığı yenilemek", "İki akademisyen ve yurt dışı yolculukları")


def listing(titles, summary="The university received an award for its work with students from many countries."):
    ds = [d("News and stories", "heading", reasons=("structured",), level=1)]
    for t in titles:
        ds += [title(t), d("About", "heading", "drop", ("block_copy",), level=3), d(summary)]
    return ds


class LinkedTitlesTest(unittest.TestCase):
    def test_titles_over_kept_summaries_are_kept(self):
        for titles in (TITLES, TITLES_TR):
            ds = listing(titles)
            self.assertEqual([ds[k].block.text for k in _linked_titles(ds)], list(titles))

    def test_titles_over_kept_bylines_are_kept(self):
        ds = [d("Topics", "heading", reasons=("structured",), level=1)]
        for t in TITLES:
            ds += [title(t, 3), d("by a member", reasons=("context",)), d("4 replies", "list", reasons=("structured",))]
        self.assertEqual(len(_linked_titles(ds)), 4)

    def test_grids_related_titles_and_short_lists_stay_out(self):
        grid = [d("Stories", "heading", reasons=("structured",), level=1)]
        for t in TITLES:
            grid += [title(t, 3), d("Read more", action="drop", reasons=("link_collection",), link=1.0)]
        self.assertEqual(_linked_titles(grid), [])
        related = listing(tuple(f"Related: {t}" for t in TITLES))
        self.assertEqual(_linked_titles(related), [])
        under = [d("Similar stories", "heading", reasons=("structured",), level=2)] + listing(TITLES)[1:]
        self.assertEqual(_linked_titles(under), [])
        self.assertEqual(_linked_titles(listing(TITLES[:2])), [])


if __name__ == "__main__":
    unittest.main()
