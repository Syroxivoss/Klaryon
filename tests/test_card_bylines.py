"""Linked bylines between the kept cards of a story list."""

import unittest

from klaryon.quality import Decision, _card_bylines
from klaryon.types import Block

BYLINES = ["By Clare Duffy, CNN", "Keely Arthur, WRAL consumer reporter", "Rick Armstrong, WRAL photojournalist"]


def cards(bylines):
    ds = []
    for n, byline in enumerate(bylines):
        ds.append(Decision(Block(f"Story {n} headline", kind="heading", link_ratio=1.0), "keep", ("structured",),
                           ("teaser_card",)))
        ds.append(Decision(Block(f"Summary {n} of the story that the card shows.", link_ratio=1.0), "keep",
                           ("structured",), ("teaser_card",)))
        ds.append(Decision(Block(byline, link_ratio=1.0), "drop", ("link_collection",), ()))
    ds.append(Decision(Block("Last story headline", kind="heading", link_ratio=1.0), "keep", ("structured",),
                       ("teaser_card",)))
    return ds


class CardBylineTest(unittest.TestCase):
    def test_bylines_between_cards_are_found(self):
        self.assertEqual(_card_bylines(cards(BYLINES)), [2, 5, 8])

    def test_two_bylines_are_not_enough(self):
        self.assertEqual(_card_bylines(cards(BYLINES[:2])), [])

    def test_sentences_are_not_bylines(self):
        lines = ["Read the full story, it is worth it.", "See more photos, all from today.", "Watch the video, it is short."]
        self.assertEqual(_card_bylines(cards(lines)), [])


if __name__ == "__main__":
    unittest.main()
