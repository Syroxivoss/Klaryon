"""Article boundaries when the containing element or an interruption is misleading."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from klaryon import filter_document
from klaryon.html import extract_html
from klaryon.pipeline import run
from klaryon.quality import comparison_decisions, filter_blocks
from klaryon.verify import verify_run


LEAD = (
    "The river passes through several small farming villages before it reaches the broad plain below the hills.",
    "In early spring the water often spreads across the lower fields and cuts off access to the old railway station.",
)
BODY = tuple(
    f"The crew at station {n} compared a fresh set of measurements with the readings from the previous autumn "
    "and noted the changes in the long term record kept by the town archivist."
    for n in range(1, 7)
)
TITLE = "<h1>Following the river</h1>"
LINKS = "".join(f'<li><a href="/item-{n}">Browse link {n}</a></li>' for n in range(18))


def prose(items):
    return "".join(f"<p>{item}</p>" for item in items)


def story(items=BODY):
    return (TITLE + prose(items[:2]) + "<h2>Survey methods</h2>" + prose(items[2:3])
            + "<h2>Findings</h2>" + prose(items[3:]))


def read(source, **kwargs):
    return filter_document(source, input_format="html", article_body=True, **kwargs)


def signal(result, name):
    return [d for d in result.decisions if name in d.evidence]


class MisplacedArticleTests(unittest.TestCase):
    def test_titled_story_inside_a_peripheral_landmark(self):
        for region, page in (("aside", "<aside><article>{}</article></aside>"),
                             ("header", "<main><header>{}</header></main>")):
            with self.subTest(region=region):
                html = page.format(story())
                result = read(html)
                self.assertEqual(result.text, read("<article>" + story() + "</article>").text)
                self.assertNotIn("Following the river", result.text)
                rows = signal(result, "story_in_" + region)
                self.assertEqual(len(rows), 9)
                self.assertTrue(all(d.block.region == region and "peripheral" in d.evidence for d in rows))
                self.assertEqual([d.block for d in rows], extract_html(html, article_body=True))
                self.assertEqual(result, filter_blocks(extract_html(html, article_body=True), web=True))
                ordinary = filter_document(html, input_format="html")
                self.assertNotIn(BODY[0], ordinary.text)
                self.assertEqual(comparison_decisions(html, "html")[2], result.decisions)

    def test_missing_close_cannot_recover_links_or_other_cards(self):
        source = (f'<aside><nav><ul>{LINKS}</ul></nav><main><article>{story()}</article>'
                  '<article><h1><a href="/other">Preview</a></h1><p>Small teaser</p></article></main>')
        result = read(source, mode="english", review_noise=True)
        self.assertIn(BODY[0], result.text)
        for unwanted in ("Browse link", "Preview", "Small teaser"):
            self.assertNotIn(unwanted, result.text)

    def test_reject_ambiguous_pages_and_unsupported_wrappers(self):
        page = f"<aside><article>{story()}</article></aside>"
        for source in (
            page + page, page + prose(LEAD), f"<main>{prose(LEAD[:1])}</main>{page}",
            page.replace(TITLE, ""), page.replace(TITLE, TITLE * 2),
            page.replace("<h2>Findings</h2>", ""), page.replace("Findings", "Survey methods"),
            page.replace(story(), story(BODY[:3])), page.replace(story(), story(BODY[:1] * 7)),
            page.replace(story(), story(tuple(f"{text} Email a@example.org." for text in BODY))),
            f"<nav><article>{story()}</article></nav>", f"<aside>{story()}</aside>",
            f"<header>{story()}</header>", f"<footer><article>{story()}</article></footer>",
        ):
            with self.subTest(source=source[:65]):
                self.assertFalse(signal(read(source), "story_in_aside"))
                self.assertFalse(signal(read(source), "story_in_header"))

    def test_contact_and_literal_offsets_survive_recovery_and_replay(self):
        extra = "<p>The complete details are available from archive@example.org on request. Use <code>a = 12</code>.</p>"
        html = "<aside><article>" + story().replace(BODY[2], BODY[2] + "</p>" + extra + "<p>") + "</article></aside>"
        result = read(html)
        d, = [d for d in result.decisions if d.masks]
        self.assertIn("[EMAIL]", d.kept_text)
        start, end = d.block.literal_spans[0]
        self.assertEqual(d.block.text[start:end], "a = 12")
        with TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "document.html"
            source.write_text(html, encoding="utf-8")
            run(source, root / "output", article_body=True, audit_corpus=True)
            self.assertTrue(verify_run(root / "output", source=source)["replayed"])
            audit = json.loads((root / "output" / "audit.jsonl").read_text(encoding="utf-8"))
            self.assertTrue(any("story_in_aside" in b["signals"] for b in audit["blocks"]))
            for p in (root / "output").iterdir():
                self.assertNotIn(b"archive@example.org", p.read_bytes())


class InterruptedArticleTests(unittest.TestCase):
    def test_reconnect_across_links_in_both_directions(self):
        for tag in ("article", "main"):
            for left, right in ((LEAD, BODY), (BODY, LEAD)):
                html = f"<{tag}>{prose(left)}<ul>{LINKS}</ul>{prose(right)}</{tag}>"
                with self.subTest(tag=tag, first=left[0]):
                    result = read(html)
                    self.assertEqual(result.text, "\n\n".join(left + right))
                    self.assertEqual([d.kept_text for d in signal(result, "article_across_links")], list(LEAD))
                    self.assertNotIn(LEAD[0], filter_document(html, input_format="html").text)
                    self.assertNotIn("Browse link", result.text)

    def test_do_not_join_unrelated_or_nonconsecutive_snippets(self):
        for left in (
            prose(LEAD[:1]), prose(LEAD[:1] * 2), prose(LEAD[:1]) + "<h2>Next</h2>" + prose(LEAD[1:]),
            prose(LEAD[:1]) + '<p class="byline">' + LEAD[1] + "</p>",
            prose(LEAD[:1]) + f'<p><a href="/read">{LEAD[1]}</a></p>',
            prose(LEAD[:1]) + "<p>Ask desk@example.org for more details. " + LEAD[1] + "</p>",
        ):
            html = f"<article>{left}<ul>{LINKS}</ul>{prose(BODY)}</article>"
            self.assertFalse(signal(read(html), "article_across_links"))
        for html in (
            f"<article>{prose(LEAD)}</article><ul>{LINKS}</ul><article>{prose(BODY)}</article>",
            f"<div>{prose(LEAD)}<ul>{LINKS}</ul>{prose(BODY)}</div>",
        ):
            self.assertFalse(signal(read(html), "article_across_links"))

    def test_tables_require_independent_sentences_before_and_after(self):
        tables = "".join(f'<h2><a href="/{i}">Section {i}</a></h2><table><tr><td>'
                         f'{text}</td></tr></table>' for i, text in enumerate(BODY[:4]))
        html = prose(LEAD) + tables + f"<ul>{LINKS}</ul>" + prose(BODY[4:] + (LEAD[0] + " Further notes.",))
        result = read(html)
        self.assertIn(LEAD[1], result.text)
        self.assertTrue(all(text in result.text for text in BODY))
        self.assertNotIn("Browse link", result.text)
        self.assertTrue(signal(result, "article_across_tables"))
        for bad in (html.replace(LEAD[1], LEAD[0]), html.replace(tables, ""),
                    html.replace(tables, tables.replace(BODY[1], BODY[0]).replace(BODY[2], BODY[0]))):
            self.assertFalse(signal(read(bad), "article_across_tables"))

    def test_short_outer_material_has_a_separate_review_reason(self):
        outside = "Find the latest company updates and announcements from our regional offices in this monthly newsletter."
        for html in (
            f"{TITLE}<p>{outside}</p><article>{prose(BODY)}</article>",
            f"<article>{TITLE}{prose(BODY)}</article><p>{outside}</p>",
        ):
            result = read(html)
            self.assertEqual(result.text, "\n\n".join(BODY))
            d, = [d for d in result.decisions if d.block.text == outside]
            self.assertEqual((d.action, d.reasons), ("review", ("outside_article",)))
            self.assertIn(outside, filter_document(html, input_format="html").text)

    def test_unmarked_or_competing_body_keeps_ordinary_selection(self):
        for html in (
            f"<article>{prose(BODY)}</article>{prose(LEAD[:1])}",
            f"<article>{TITLE}{prose(BODY)}</article>{prose(LEAD)}",
            f"<article>{TITLE}{prose(BODY)}</article><blockquote>{LEAD[0]}</blockquote>",
            f"<article>{TITLE}{prose(BODY)}</article><article>{TITLE}{prose(BODY[::-1])}</article>",
        ):
            self.assertFalse(any(d.reasons == ("outside_article",) for d in read(html).decisions))
