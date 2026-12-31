"""A "Reviews for this item" section with a decimal rating summary."""

import unittest

from klaryon.quality import Decision, _customer_reviews
from klaryon.types import Block


def keep(text, kind="paragraph"):
    return Decision(Block(text, kind=kind, region="main"), "keep", ("context",), ())


class ItemReviewTest(unittest.TestCase):
    def test_reviews_for_this_item_open_the_section(self):
        ds = [keep("A handmade stoneware mug glazed in earthy tones, made to order in our studio."),
              keep("Reviews for this item (76)", "heading"), keep("5.0 /5"), keep("item average"),
              keep("Just an absolutely gorgeous mug, well packed and lovely to hold.")]
        self.assertEqual(_customer_reviews(ds), [1, 2, 3, 4])

    def test_a_press_quote_scored_out_of_five_does_not(self):
        ds = [keep("Reviews", "heading"), keep("“The best battle royale game.” 5/5 – a games magazine")]
        self.assertEqual(_customer_reviews(ds), [])


if __name__ == "__main__":
    unittest.main()
