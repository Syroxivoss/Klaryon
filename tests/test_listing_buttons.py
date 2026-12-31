"""Buttons and social handles are not items of a listing page."""

import unittest

from klaryon.quality import Decision, _listing_body
from klaryon.types import Block


def linked(text, kind="list"):
    return Decision(Block(text, kind=kind, link_ratio=1.0, region="main"), "drop", ("link_collection",), ())


class ListingButtonTest(unittest.TestCase):
    def test_shop_buttons_and_handles_are_left_out(self):
        ds = [linked(f"Percale sheet set in a crisp cool weave number {n}") for n in range(12)]
        ds += [linked("Shop Now", "paragraph"), linked("Follow @brooklinen", "paragraph"), linked("@luckyandi")]
        found = _listing_body(ds)
        self.assertEqual(found, list(range(12)))


if __name__ == "__main__":
    unittest.main()
