"""Coupon card titles above the same repeated fine print."""

import unittest

from klaryon.quality import Decision, _card_titles
from klaryon.types import Block

FINE = "Must be presented before start of work."


def title(text):
    return Decision(Block(text, kind="heading", link_ratio=1.0, region="body"), "drop", ("link_collection",), ())


def fine(action="keep", reasons=("structured",)):
    return Decision(Block(FINE, kind="list", region="body"), action, reasons, ())


class CouponCardTest(unittest.TestCase):
    def test_titles_over_copied_fine_print_are_cards(self):
        ds = [title("Price Match Guarantee"), fine(), title("10% Off Panel Upgrade"), fine(),
              title("$25 Off Troubleshooting"), fine("drop", ("block_copy",)),
              title("$50 Off Surge Protector"), fine("drop", ("block_copy",))]
        self.assertEqual(_card_titles(ds), [0, 2, 4, 6])

    def test_copies_alone_do_not_make_cards(self):
        ds = [title("Price Match Guarantee"), fine()]
        for name in ("$25 Off Troubleshooting", "$50 Off Surge Protector", "$50 Off Repair"):
            ds += [title(name), fine("drop", ("block_copy",))]
        self.assertEqual(_card_titles(ds), [])


if __name__ == "__main__":
    unittest.main()
