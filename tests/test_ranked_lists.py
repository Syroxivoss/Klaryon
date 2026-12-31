"""Pages of top ten lists that name the same titles in another order."""

import unittest

from klaryon.quality import Decision, _ranked_lists
from klaryon.types import Block

TITLES = ["The Long Night Inquiry", "Harbor of Lies", "Nine Days in April", "The Quiet Witness",
          "Paper Trail North", "A Town Without Names", "Glass House Files", "The Last Ferry"]
TITLES_TR = ["Uzun Gece Soruşturması", "Yalanlar Limanı", "Nisanda Dokuz Gün", "Sessiz Tanık",
             "Kuzeydeki Kâğıt İzi", "İsimsiz Kasaba", "Cam Ev Dosyaları", "Son Vapur"]


def kept(text, kind="paragraph", region="article", link=0.0):
    return Decision(Block(text, kind=kind, region=region, link_ratio=link), "keep", ("structured",), ())


def page(titles, label="Lara's top five shows:", region="article", link=0.0):
    """Decisions as the copy check leaves them: later lists lose the titles named before."""
    ds = [kept("Best shows of the year", "heading", region)]
    seen = set()
    for name, pick in ((label, titles[0:5]),
                       ("Toby's top five shows:", [titles[4], titles[2], titles[5], titles[0], titles[6]]),
                       ("Kevin's top five shows:", titles[0:5])):
        ds.append(kept(name, region=region))
        for t in pick:
            d = kept(t, "list", region, link)
            if t in seen:
                d = Decision(d.block, "drop", ("block_copy",), ())
            seen.add(t)
            ds.append(d)
    return ds


class RankedListTest(unittest.TestCase):
    def test_a_list_in_another_order_keeps_its_repeated_titles(self):
        for titles in (TITLES, TITLES_TR):
            ds = page(titles)
            found = _ranked_lists(ds)
            self.assertEqual([ds[k].block.text for k in found], [titles[4], titles[2], titles[0]])

    def test_a_list_copied_in_order_stays_dropped(self):
        ds = page(TITLES)
        # Kevin's list repeats Lara's in the same order, so none of it comes back.
        self.assertTrue(all(k < len(ds) - 6 for k in _ranked_lists(ds)))

    def test_needs_an_opener_text_and_main_region(self):
        self.assertEqual(_ranked_lists(page(TITLES, region="aside")), [])
        self.assertEqual(_ranked_lists(page(TITLES, link=1.0)), [])
        no_label = page(TITLES)
        no_label[7] = Decision(no_label[7].block, "drop", ("ui_text",), ())
        self.assertEqual(_ranked_lists(no_label), [])


if __name__ == "__main__":
    unittest.main()
