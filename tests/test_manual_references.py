"""An explanatory reference sentence can contain many links to sections of a manual."""

import unittest

from klaryon import filter_document
from klaryon.html import extract_html


INTRO = "<p>We read the last measurement before removing any instrument from the outdoor enclosure.</p>"
CLOSE = "<p>The next observation will establish whether we need to change the sampling interval.</p>"
SOURCE = (
    '<a href="private-guide.html">The field manual</a> explains how to interpret '
    '<a href="private-guide.html#rain">rainfall charts</a> and '
    '<a href="private-guide.html#wind">wind directions</a>, while the '
    '<a href="/other.htm">weather handbook</a> gives examples of '
    '<a href="/other.htm#heat">temperature changes</a> and '
    '<a href="/other.htm#air">air pressure</a>.'
)


def page(value=SOURCE, region="main"):
    return f"<{region}>{INTRO}{CLOSE}<h3>Other resources</h3><p>{value}</p></{region}>"


def linked(text, **options):
    result = filter_document(text, input_format="html", article_body=True, **options)
    return [d for d in result.decisions if d.reasons == ("linked_prose",)]


class ManualReferences(unittest.TestCase):
    def test_explanatory_reference_in_an_article_or_main_region(self):
        for region in ("article", "main"):
            html = page(region=region)
            for opts in ({}, {"mode": "english"}, {"review_noise": True}, {"review_repeats": True}):
                ref, = linked(html, **opts)
                self.assertEqual(ref.action, "keep")
                self.assertIn("link_heavy", ref.evidence)
                self.assertIn("wind directions, while the weather handbook", ref.kept_text)
            self.assertNotIn("private-guide", repr(extract_html(html, article_body=True)))
            default = filter_document(html, input_format="html")
            self.assertEqual(default.decisions[-1].reasons, ("link_collection",))

    def test_directory_below_the_sentence_remains_separate(self):
        directory = '<p>Next <a href="/more">The history of climate</a> and <a href="/prev">older maps</a></p>'
        source = page().replace("</main>", directory + "</main>")
        result = filter_document(source, input_format="html", article_body=True)
        self.assertEqual(result.decisions[-2].reasons, ("linked_prose",))
        self.assertNotIn("older maps", result.text)

    def test_two_distinct_paragraphs_in_one_body_are_required(self):
        for html in (page(region="body"), page(region="nav"), page(region="aside"),
                     page().replace(CLOSE, INTRO), page().replace(CLOSE, ""),
                     page().replace(CLOSE, "</main><main>" + CLOSE),
                     page().replace("<h3>", '<h3><a href="/other">').replace("</h3>", "</a></h3>"),
                     page('<button>See</button>' + SOURCE), page().replace("<p><a", '<p class="sponsor"><a')):
            self.assertFalse(linked(html))

    def test_sections_must_belong_to_their_manual(self):
        for change in (
            SOURCE.replace("private-guide.html#rain", "daily.html#rain"),
            SOURCE.replace("#air", "#heat"), SOURCE.replace("#heat", ""),
            SOURCE.replace("/other.htm#air", "private-guide.html#air"),
            SOURCE.replace("private-guide.html", "private-guide.com"),
            SOURCE.replace("private-guide.html", "https://example.org/guide.html"),
            SOURCE.replace("/other.htm", "//cdn.example.org/other.htm"),
            SOURCE.replace("/other.htm", "/other.htm?item=1"),
            SOURCE.replace("href=", "download href=", 1),
            SOURCE.replace("href=", 'role="button" href=', 1),
            SOURCE.replace("href=", 'rel="sponsored" href=', 1),
            SOURCE.replace("href=", 'target="_blank" href=', 1),
            SOURCE.replace("gives examples of", "subscribe to our"),
            SOURCE.replace("while the", "and editor@example.org"),
            SOURCE.replace("explains how to interpret", "and"),
            SOURCE.replace("and ", "or ").rstrip("."), SOURCE.replace("while the", ". The"),
        ):
            with self.subTest(source=change):
                self.assertFalse(linked(page(change)))
                self.assertFalse(linked(page(change), mask_contacts=False))

    def test_the_link_limit_does_not_truncate_visible_text(self):
        links = "".join(f' <a href="/other.htm#ref-{i}">chapter</a>' for i in range(7))
        html = page(SOURCE[:-1] + links + ".")
        self.assertFalse(linked(html))
        self.assertEqual(extract_html(html, article_body=True)[-1].text.count("chapter"), 7)
