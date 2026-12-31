"""Lists set under the kept section headings of one article."""

import unittest

from klaryon.quality import Decision, _headed_lists
from klaryon.types import ArticleMark, Block

MARK = ArticleMark(scope=1)
TOPICS = ["Divorce", "Child Support", "Name Change", "Paternity", "Identity Theft"]


def block(text, kind, link_ratio=0.0):
    return Block(text, kind=kind, link_ratio=link_ratio, region="article", article=MARK)


def article(topics, described=True, prose=3):
    ds = [Decision(block(f"Paragraph {n} explains how these free court forms are filled out and filed.", "paragraph"),
                   "keep", ("prose",), ()) for n in range(prose)]
    for topic in topics:
        ds.append(Decision(block(f"{topic} forms", "heading"), "keep", ("structured",), ()))
        for k in range(2):
            ds.append(Decision(block(f"{topic} form {k}", "list", 0.96), "review", ("linked_structure",), ()))
            if described:
                ds.append(Decision(block(f"Use this form when the court has already opened your case {k}.", "list"),
                                   "review", ("detached_from_body",), ()))
    return ds


class HeadedListTest(unittest.TestCase):
    def test_described_lists_under_five_headings_are_found(self):
        ds = article(TOPICS)
        found = _headed_lists(ds)
        self.assertEqual(len(found), 20)
        self.assertTrue(all(ds[i].block.kind == "list" for i in found))

    def test_four_sections_are_not_enough(self):
        self.assertEqual(_headed_lists(article(TOPICS[:4])), [])

    def test_bare_label_lists_stay_out(self):
        self.assertEqual(_headed_lists(article(TOPICS, described=False)), [])

    def test_an_article_without_prose_stays_out(self):
        self.assertEqual(_headed_lists(article(TOPICS, prose=2)), [])


if __name__ == "__main__":
    unittest.main()
