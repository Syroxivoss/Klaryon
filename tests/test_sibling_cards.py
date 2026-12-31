"""The other cards of a grid in which at least three cards were kept."""

import unittest

from klaryon.quality import Decision, _sibling_cards
from klaryon.types import ArticleMark, Block


def card(scope, name, description, kept):
    mark = ArticleMark(scope=scope)
    head = Block(name, kind="heading", link_ratio=1.0, region="article", article=mark)
    text = Block(description, kind="paragraph", region="article", article=mark)
    counts = Block(f"Python {scope},223 685 Built by {scope}99 stars today", kind="paragraph", link_ratio=0.24,
                   region="article", article=mark)
    if kept:
        return [Decision(head, "keep", ("structured",), ("card_title",)),
                Decision(text, "keep", ("prose",), ()),
                Decision(counts, "review", ("detached_from_body",), ())]
    return [Decision(head, "review", ("linked_structure",), ()),
            Decision(text, "review", ("detached_from_body",), ()),
            Decision(counts, "review", ("detached_from_body",), ())]


def grid(kept, left):
    ds = []
    for n in range(kept + left):
        ds += card(n + 1, f"owner{n} / project{n}", f"A tool number {n} for codex", n < kept)
    return ds


class SiblingCardTest(unittest.TestCase):
    def test_remaining_cards_and_count_lines_are_found(self):
        ds = grid(3, 3)
        found = _sibling_cards(ds)
        # Every card's count line, and the head and description of each left-out card.
        self.assertEqual(len(found), 3 + 3 * 3)
        self.assertTrue(all(ds[i].action != "keep" for i in found))

    def test_two_kept_cards_are_not_enough(self):
        self.assertEqual(_sibling_cards(grid(2, 4)), [])


if __name__ == "__main__":
    unittest.main()
