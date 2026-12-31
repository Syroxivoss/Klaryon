"""Rows of a data table whose cells link to the things they name."""

import unittest

from klaryon.quality import Decision, _linked_tables
from klaryon.types import Block


def decisions(rows, link_ratio=0.95, heading_kept=True):
    ds = [Decision(Block("List of laureates", kind="heading", region="main"),
                   "keep" if heading_kept else "review", ("structured",) if heading_kept else ("detached_from_body",), ())]
    ds += [Decision(Block(str(1900 + 10 * n), kind="list", link_ratio=1.0, region="nav"), "drop", ("navigation",), ())
           for n in range(6)]
    ds += [Decision(Block(f"{1901 + n} Winner {n} Chemist {n} Doctor {n}", kind="table", link_ratio=link_ratio,
                          region="main"), "review", ("linked_structure",), ()) for n in range(rows)]
    return ds


class LinkedTableTest(unittest.TestCase):
    def test_a_long_table_below_a_kept_heading_is_found(self):
        self.assertEqual(_linked_tables(decisions(12)), list(range(7, 19)))

    def test_a_short_table_is_not(self):
        self.assertEqual(_linked_tables(decisions(9)), [])

    def test_rows_made_only_of_links_are_not(self):
        self.assertEqual(_linked_tables(decisions(12, link_ratio=1.0)), [])

    def test_a_table_under_a_left_out_block_is_not(self):
        self.assertEqual(_linked_tables(decisions(12, heading_kept=False)), [])


if __name__ == "__main__":
    unittest.main()
