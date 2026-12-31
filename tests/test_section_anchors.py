"""A section heading with a permalink mark does not end the main span."""

import unittest

from klaryon.quality import _Observed, _main_span
from klaryon.types import Block

PROSE = ("This endpoint creates a new charge on the account, and the response describes the charge "
         "together with the balance transaction that records the money it moved.")


def row(text, kind="paragraph", link_ratio=0.0, flags=(), dense=False):
    return _Observed(Block(text, kind=kind, link_ratio=link_ratio, region="main"), len(text.split()), flags, 0, dense)


def title(text):
    return row(text, kind="heading", link_ratio=1.0, flags=("link_heavy", "short", "no_terminal"))


def rows():
    code = row('{ "id": "ch_1" }', kind="code", flags=("no_terminal",))
    return [row(PROSE, dense=True), code, title("Create a charge¶"), row("Parameters", flags=("short", "no_terminal")),
            code, title("Update a charge¶"), row("Parameters", flags=("short", "no_terminal")),
            row(PROSE + " Again.", dense=True)]


class SectionAnchorTest(unittest.TestCase):
    def test_a_linked_section_heading_stays_inside_the_span(self):
        self.assertEqual(_main_span(rows()), (0, 7))

    def test_a_linked_title_without_the_mark_still_ends_it(self):
        card = rows()
        card[2], card[5] = title("Create a charge"), title("Update a charge")
        self.assertNotEqual(_main_span(card), (0, 7))


    def test_a_permalink_line_after_the_heading_counts_as_well(self):
        written = rows()
        for at, name in ((5, "Update a charge"), (2, "Create a charge")):
            written[at] = title(name)
            written.insert(at + 1, row(f"Section titled “{name}”", link_ratio=1.0, flags=("link_heavy", "short")))
        self.assertEqual(_main_span(written), (0, 9))


    def test_a_heading_named_in_the_table_of_contents_is_followed(self):
        def nav(text):
            return _Observed(Block(text, kind="list", link_ratio=1.0, region="nav"), len(text.split()),
                             ("navigation", "link_heavy", "short"), 0, False)

        page = [nav("About this series"), nav("What you'll learn"), row(PROSE, dense=True),
                row(PROSE + " Again.", dense=True), title("What you'll learn"),
                row("Set up the desktop app", kind="list", flags=("short", "no_terminal")),
                row("Run your first container", kind="list", flags=("short", "no_terminal"))]
        self.assertEqual(_main_span(page), (2, 6))


if __name__ == "__main__":
    unittest.main()
