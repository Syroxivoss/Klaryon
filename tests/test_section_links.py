"""Recover article section labels without treating a directory of links as prose."""

from dataclasses import replace
import unittest

from klaryon import filter_blocks, filter_document
from klaryon.html import extract_html


INTRO = "<p>Researchers mapped seasonal changes across three different parts of the valley over a full decade.</p>"


def section(name, *, tag="h2", attr="", destination=None, count=2, title=None):
    label = title or f"Water quality at {name}"
    href = destination or f"private-{name}"
    items = [
        f"The recorded temperature at {name} remained close to the historic summer average.",
        f"The second team collected its own samples from the main river crossing at {name}.",
        f"The deposits at {name} contained tiny fragments of several kinds of sediment.",
    ]
    return (f'<{tag}><a {attr} href="{href}">{label}</a></{tag}>'
            + "".join(f"<p>{s}</p>" for s in items[:count]))


NAMES = ("Greenwood", "Clearwater", "Westwood")
FIRST, SECOND, THIRD = [section(name) for name in NAMES]


def headings(raw):
    result = filter_document(raw, input_format="html", article_body=True)
    return [d.kept_text for d in result.decisions if d.reasons == ("linked_heading",)]


def article(body):
    return f"<article>{INTRO}{body}</article>"


class SectionLinkTests(unittest.TestCase):
    def test_multiple_destinations_with_explanatory_sections(self):
        for level in ("h2", "h3", "h4"):
            html = article("<div>" + "".join(section(s, tag=level, count=3) for s in NAMES) + "</div>")
            self.assertEqual(headings(html), [f"Water quality at {name}" for name in NAMES])
            blocks = extract_html(html, article_body=True)
            self.assertEqual([replace(b, article=None) for b in blocks], extract_html(html))
            self.assertNotIn("private-", repr(blocks))
            result = filter_document(html, input_format="html", article_body=True)
            self.assertEqual(filter_blocks(blocks, web=True), result)
            self.assertEqual(result.text, "\n\n".join(b.text for b in blocks))
            default = filter_document(html, input_format="html")
            self.assertEqual(default.text, "\n\n".join(b.text for b in blocks if b.kind == "paragraph"))

    def test_context_must_be_local_and_continuous(self):
        for value in (
            FIRST + SECOND, FIRST + SECOND + section(NAMES[2], count=1),
            FIRST + section(NAMES[1], count=0) + THIRD,
            FIRST + SECOND + "<h3>Sources</h3>" + THIRD,
            FIRST + SECOND + "<p>Brief note.</p>" + THIRD,
            FIRST + SECOND + "<p class='byline'>By our editor</p>" + THIRD,
            FIRST + SECOND + "</article><article>" + INTRO + THIRD,
            FIRST + SECOND + "<div>" + THIRD + "</div>",
            FIRST + SECOND + section(NAMES[2], tag="h3"),
            FIRST + SECOND + section(NAMES[2], tag="h1"),
            FIRST + SECOND + THIRD.replace("at Westwood remained", "at Greenwood remained"),
        ):
            with self.subTest(value=value):
                self.assertEqual(headings(article(value)), [])
        self.assertEqual(headings("<article>" + FIRST + SECOND + THIRD + "</article>"), [])
        self.assertEqual(headings("<main>" + INTRO + FIRST + SECOND + THIRD + "</main>"), [])
        links = "".join(section(name, count=0) for name in NAMES)
        self.assertEqual(headings(article(links + INTRO)), [])

    def test_ambiguous_titles_and_links_are_not_recovered(self):
        for options in (
            {"title": "Water quality at Greenwood"}, {"destination": "private-Greenwood#note"},
            {"title": "Water"}, {"title": "More information at www.example.org"},
            {"title": "Subscribe to our newsletter"}, {"title": "Contact staff@example.org"},
            {"title": "<code>Water quality values</code>"}, {"destination": "mailto:test@example.org"},
            {"destination": "#part"}, {"attr": "download"}, {"attr": 'role="button"'},
            {"attr": 'rel="sponsored"'}, {"attr": 'class="sponsored-content"'},
            {"title": 'Water quality</a> <a href="other">at Westwood'},
        ):
            with self.subTest(options=options):
                self.assertEqual(headings(article(FIRST + SECOND + section(NAMES[2], **options))), [])

    def test_many_destinations_use_bounded_local_numbers(self):
        source = article("".join(
            f'<h3><a href="private-{i}">River delta {i}</a></h3>' for i in range(514)
        ))
        blocks = extract_html(source, article_body=True)
        links = [b.article.section_link for b in blocks if b.kind == "heading"]
        self.assertEqual([link[-1] for link in links if link], list(range(1, 513)))
        self.assertEqual(links[-2:], [None, None])
        self.assertNotIn("private-", repr(blocks))
        self.assertEqual(headings(source), [])

    def test_rejected_widgets_cannot_connect_two_short_runs(self):
        group = FIRST + SECOND + THIRD
        for tag in ("aside", "nav", "header", "footer", "figure", "form", "table", "blockquote"):
            self.assertEqual(headings(article(f"<{tag}>{group}</{tag}>")), [])
        for label in ("related-posts", "teaser", "ad", "social", "share-buttons", "partners"):
            self.assertEqual(headings(article(f'<div class="{label}">{group}</div>')), [])
        source = article(group + "<p>Break.</p>" + section("Barton") + section("Milford"))
        self.assertEqual(headings(source), [f"Water quality at {name}" for name in NAMES])
