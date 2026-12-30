"""Only a repeated pattern of linked headlines should connect two parts of one article."""

import unittest

from klaryon import filter_document
from klaryon.quality import comparison_decisions


BEFORE = (
    "<p>Last spring two families moved to an old house by the railway station near our village.</p>"
    "<p>Their children arrived in September and helped to rebuild the public gardens beside the railway.</p>"
)
AFTER = (
    "<p>When the days got colder, most of the plants remained green until the first night of frost.</p>"
    "<p>The owners agreed to keep the narrow paths open so that everyone could enjoy the garden.</p>"
)
LABEL = "<h3>You may like</h3>"
CREDIT = '<p>By <a href="/editor">River Desk</a></p>'
TITLE = "<h1>How we redesigned the village garden</h1>"
LEAD = (
    "<h2>Despite a long summer without rainfall, the garden did not lose a single tree "
    "or shrub during its first year.</h2>"
)
AUTHOR = '<p class="byline">By <a href="/writer">Garden Desk</a></p>'
PUBLISHED = "<p>Published: May 8, 2024 08:15:40 AM UTC</p>"
PHOTO = '<p class="caption">The garden from the eastern gate</p>'


def links(count=3, kind="h2", credit="", cards=False):
    parts = []
    for i in range(count):
        entry = f'<{kind}><a href="/news/{i}">The season in garden number {i}</a></{kind}>{credit}'
        parts.append(f"<article>{entry}</article>" if cards else entry)
    items = "".join(parts)
    return f"<ul>{items}</ul>" if kind == "li" else items


def examine(source, **options):
    return filter_document(source, input_format="html", article_body=True, **options)


def interrupted(snippet, scope="main"):
    return f"<{scope}>{BEFORE}{snippet}{AFTER}</{scope}>"


def joined(result):
    return [d for d in result.decisions if "article_link_box" in d.evidence]


def recovered(result):
    return [d for d in result.decisions if d.reasons == ("standfirst",)]


class LinkedHeadlines(unittest.TestCase):
    def test_plain_article_across_a_heading_strip(self):
        source = interrupted("<h2>Related stories</h2>" + links(5), "body")
        result = examine(source)
        self.assertEqual(result.text, examine(BEFORE + AFTER).text)
        self.assertEqual(len(joined(result)), 6)
        self.assertEqual(result.decisions, comparison_decisions(source, "html")[2])
        self.assertNotIn("/news/", repr(result.decisions))
        self.assertFalse(joined(filter_document(source, input_format="html")))

    def test_lists_signed_headings_and_individual_cards(self):
        for group in (links(kind="li"), links(credit=CREDIT), links(kind="p", cards=True)):
            with self.subTest(group=group):
                result = examine(interrupted("<h3>More stories you might like</h3>" + group))
                self.assertEqual(result.text, examine(BEFORE + AFTER).text)
                self.assertEqual(joined(result)[0].reasons, ("related_links",))
                self.assertTrue(all(not d.kept_text for d in joined(result)))

    def test_generic_reading_list_needs_its_own_box(self):
        for title in ("More stories", "Other news", "İlgili yazılar", "You may like"):
            source = interrupted(f'<div class="notes"><h3>{title}</h3>{links(kind="li")}</div>')
            self.assertFalse(joined(examine(source)))
        source = interrupted("<h2>İlginizi çekebilecek yazılar</h2>" + links(kind="li"))
        self.assertEqual(len(joined(examine(source))), 4)

    def test_no_bridge_across_different_owners(self):
        source = f"<article>{BEFORE}{LABEL}{links()}</article><article>{AFTER}</article>"
        self.assertFalse(joined(examine(source)))

    def test_links_require_distinct_titles_and_eligible_destinations(self):
        for group in (
            links(1), links(9), links().replace("/news/2", "/news/1#later"),
            links().replace("garden number 2", "garden number 1"),
            links().replace('href="/news/2"', 'href="/news/2" rel="sponsored"'),
            links().replace('href="/news/1"', 'href="/news/1" onclick="return false"'),
            links().replace("garden number 2", "garden <code>number 2</code>"),
            links().replace("garden number 2", "garden desk@example.org"),
            links().replace("garden number 2", "garden Subscribe now"),
            links(credit=CREDIT).replace(CREDIT, "", 1),
        ):
            with self.subTest(group=group):
                self.assertFalse(joined(examine(interrupted(LABEL + group))))
        self.assertFalse(joined(examine(interrupted("<h2>References</h2>" + links()))))

    def test_unscoped_summary_with_caption_and_publication_date(self):
        for stamps in (PUBLISHED, PUBLISHED + "<p>Updated: 2024-05-10</p>"):
            source = TITLE + LEAD + AUTHOR + stamps + PHOTO + BEFORE + AFTER
            result = examine(source)
            self.assertEqual(len(recovered(result)), 1)
            self.assertTrue(result.text.startswith("Despite a long summer"))
            self.assertIn("did not lose", result.text)
            self.assertNotIn("Published", result.text)
            self.assertNotIn("eastern gate", result.text)

    def test_ambiguous_summaries_stay_out(self):
        for gap in (
            PUBLISHED + PHOTO, AUTHOR + PHOTO, AUTHOR + PUBLISHED,
            AUTHOR + "<p>Published: 2024-02-31</p>" + PHOTO,
            AUTHOR + "<p>Updated: 2024-10-09</p>" + PHOTO,
            AUTHOR + PUBLISHED + "<p>Other story</p>" + PHOTO,
            AUTHOR.replace("By ", "Shop ") + PUBLISHED + PHOTO,
        ):
            with self.subTest(gap=gap):
                self.assertFalse(recovered(examine(TITLE + LEAD + gap + BEFORE + AFTER)))
        for head in (LEAD.replace("a long", "a <code>long</code>"),
                     LEAD.replace("year.", "year"), LEAD.replace("Despite", "Subscribe now despite")):
            self.assertFalse(recovered(examine(TITLE + head + AUTHOR + PUBLISHED + PHOTO + BEFORE + AFTER)))
        copy = LEAD.replace("h2>", "p>")
        self.assertFalse(recovered(examine(TITLE + LEAD + AUTHOR + PUBLISHED + PHOTO + BEFORE + copy + AFTER)))
