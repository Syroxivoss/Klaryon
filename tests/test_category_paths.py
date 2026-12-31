"""Linked category paths repeated on the cards of a shop grid."""

import unittest

from klaryon.quality import Decision, _category_paths
from klaryon.types import Block

PATHS = ["Travel Gear / On Sale / Outdoor Gear", "Cooking / On Sale / Outdoor Gear",
         "On Sale / Outdoor Gear / Luggage", "Camping Accessories / On Sale / Outdoor Gear"]


def kept(text, link_ratio, kind="list"):
    return Decision(Block(text, kind=kind, link_ratio=link_ratio, region="main"), "keep", ("structured",), ())


def grid(paths, link_ratio=0.93):
    ds = []
    for n, path in enumerate(paths):
        ds += [kept(path, link_ratio), kept(f"Gear item {n}", 1.0, "heading"),
               kept(f"The gear item {n} keeps your camp kit tidy and dry on long trips.", 0.0)]
    return ds


class CategoryPathTest(unittest.TestCase):
    def test_repeated_linked_paths_are_found(self):
        ds = grid(PATHS)
        self.assertEqual(_category_paths(ds), [0, 3, 6, 9])

    def test_two_paths_are_not_enough(self):
        self.assertEqual(_category_paths(grid(PATHS[:2])), [])

    def test_unlinked_paths_stay(self):
        self.assertEqual(_category_paths(grid(PATHS, link_ratio=0.2)), [])

    def test_long_parts_are_not_labels(self):
        sentences = ["Mix the flour / water and salt until the dough is smooth and soft / then rest it"] * 4
        self.assertEqual(_category_paths(grid(sentences)), [])


if __name__ == "__main__":
    unittest.main()
