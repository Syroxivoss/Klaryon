"""Reading list entries that name their authors beside the linked title."""

import unittest

from klaryon.quality import Decision, _cited_items
from klaryon.types import Block

ENTRIES = [
    "Ankur Moitra. Algorithmic Aspects of Machine Learning",
    "Tselil Schramm. The Sum-of-Squares Algorithmic Paradigm in Statistics",
    "Sanjeev Arora. Theory of Deep Learning",
    "Song Mei. Mean Field Asymptotics in Statistical Learning",
    "Filtered PCA: [Chen-Klivans-Meka '20], [Chen-Meka '20]",
    "List-decodable linear regression: [Karmalkar-Klivans-Kothari '19], [Raghavendra '20]",
]


def decisions(entries=ENTRIES, opener="keep"):
    ds = [Decision(Block("Some relevant past courses", kind="heading", region="body"), opener, ("structured",), ())]
    ds += [Decision(Block(text, kind="list", link_ratio=0.7, region="body"), "review", ("web_ui",), ("link_heavy",))
           for text in entries]
    return ds


class CitedItemTest(unittest.TestCase):
    def test_entries_under_a_kept_heading_are_found(self):
        self.assertEqual(_cited_items(decisions()), list(range(1, 7)))

    def test_five_entries_are_not_enough(self):
        self.assertEqual(_cited_items(decisions(ENTRIES[:5])), [])

    def test_entries_need_a_kept_opener(self):
        self.assertEqual(_cited_items(decisions(opener="review")), [])

    def test_plain_linked_titles_are_not_entries(self):
        self.assertEqual(_cited_items(decisions([f"Read the full story number {n} here" for n in range(6)])), [])


if __name__ == "__main__":
    unittest.main()
