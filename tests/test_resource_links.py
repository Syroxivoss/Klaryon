"""Bare links inside a kept list of linked resources."""

import unittest

from klaryon.quality import Decision, _resource_links
from klaryon.types import Block


def item(text, action="keep", reasons=("structured",), link_ratio=0.7, kind="list"):
    return Decision(Block(text, kind=kind, link_ratio=link_ratio, region="main"), action, reasons, ())


def bare(text):
    return item(text, "review", ("linked_structure",), 1.0)


RESOURCES = [item(f"Performance Tuning Guide part {n} by Frank Wiles") for n in range(5)]


class ResourceLinkTest(unittest.TestCase):
    def test_bare_links_between_kept_resources_are_found(self):
        ds = RESOURCES[:3] + [bare("Using EXPLAIN"), bare("Planner Statistics")] + RESOURCES[3:]
        self.assertEqual(_resource_links(ds), [3, 4])

    def test_links_between_two_headings_are_not(self):
        heading = item("Related", kind="heading", link_ratio=0.0)
        ds = RESOURCES + [heading, bare("Using EXPLAIN"), bare("Planner Statistics"), heading]
        self.assertEqual(_resource_links(ds), [])

    def test_a_page_without_a_resource_list_is_left_alone(self):
        ds = RESOURCES[:2] + [bare("Using EXPLAIN")] + RESOURCES[2:4]
        self.assertEqual(_resource_links(ds), [])


if __name__ == "__main__":
    unittest.main()
