"""Recover multi-sentence reference paragraphs only when the surrounding article supports it."""

from itertools import permutations
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from klaryon import filter_blocks, filter_document
from klaryon.html import extract_html
from klaryon.pipeline import run
from klaryon.verify import verify_run


FIRST = "The survey team measured water temperatures along the entire southern coastline last winter."
SECOND = "Scientists from another institute reviewed the team's methods and repeated the measurements."
CITES = (
    'The study examined <a href="first-private">the effects of rising ocean temperatures on the '
    'nesting habits of the common tern</a>.',
    'It also reported <a href="second-private">the rate of nest abandonment in the largest breeding '
    'colonies along this coast</a>.',
    "The second group did not leave the island in winter.",
)
PARAGRAPH = "<p>" + " ".join(CITES) + "</p>"
BEFORE, AFTER = f"<p>{FIRST}</p>", f"<p>{SECOND}</p>"


def article(inner):
    return f"<article>{inner}</article>"


def evaluate(body):
    return filter_document(body, input_format="html", article_body=True)


class LinkedProseTests(unittest.TestCase):
    def test_sentence_order_positions_and_unlinked_heading(self):
        for order in permutations(CITES):
            html = "<p>" + " ".join(order) + "</p>"
            for content in (html + "<h2>Method</h2>" + BEFORE + AFTER,
                            BEFORE + html + AFTER, BEFORE + AFTER + html):
                with self.subTest(content=content):
                    doc = article(content)
                    current = evaluate(doc)
                    candidate, = [d for d in current.decisions if d.reasons == ("linked_prose",)]
                    self.assertEqual(candidate.action, "keep")
                    self.assertEqual(candidate.evidence, ("link_heavy",))
                    self.assertIn(candidate.block.text, current.text)
                    self.assertNotIn(candidate.block.text, filter_document(doc, input_format="html").text)
                    self.assertEqual(current, filter_blocks(extract_html(doc, article_body=True), web=True))
                    self.assertNotIn("-private", repr(current))

    def test_distinct_targets_and_editorial_links(self):
        for target in ("", "#note", "first-private", "first-private#details",
                       "mailto:a@example.org", "tel:1234", "other:value"):
            with self.subTest(target=target):
                doc = article(BEFORE + PARAGRAPH.replace("second-private", target) + AFTER)
                self.assertEqual(evaluate(doc).text, FIRST + "\n\n" + SECOND)
        for attr in ("download", 'rel="nofollow SPONSORED"', 'rel="ugc"', 'role="button"',
                     'class="newsletterButton"'):
            with self.subTest(attr=attr):
                doc = article(BEFORE + PARAGRAPH.replace("<a ", f"<a {attr} ", 1) + AFTER)
                self.assertEqual(evaluate(doc).text, FIRST + "\n\n" + SECOND)

    def test_require_multiple_linked_sentences_and_an_intact_one(self):
        first, second, whole = CITES
        for text in (first + " " + second, first + " " + whole,
                     first[:-1] + " and " + second + " " + whole,
                     first + " " + second + " The result changed.",
                     first + " " + second + " " + whole[:-1],
                     first + " " + second + " " + whole + " Subscribe to our newsletter.",
                     first + " " + second + " " + whole + " Contact tests@example.org.",
                     first + " " + second + " " + whole + " Type <code>show</code>.",
                     first.replace("</a>", '</a><a href="x">Next</a>') + " " + second + " " + whole):
            with self.subTest(text=text):
                doc = article(BEFORE + "<p>" + text + "</p>" + AFTER)
                self.assertNotIn(("linked_prose",), [d.reasons for d in evaluate(doc).decisions])

    def test_support_must_be_local_and_distinct(self):
        for body in (PARAGRAPH, BEFORE + PARAGRAPH, BEFORE * 2 + PARAGRAPH,
                     BEFORE + "</article><article>" + PARAGRAPH + AFTER,
                     PARAGRAPH + "<ul><li>Other sections</li></ul>" + BEFORE + AFTER,
                     PARAGRAPH + '<h2><a href="linked">Sources</a></h2>' + BEFORE + AFTER):
            with self.subTest(body=body):
                result = evaluate(article(body))
                self.assertNotIn(("linked_prose",), [d.reasons for d in result.decisions])

    def test_promotions_and_other_regions_cannot_supply_linked_prose(self):
        for label in ("sponsored", "cta", "newsLetter", "site-newsletter", "ad_container",
                      "partnerContent", "copyright", "share-buttons", "entry-promo"):
            doc = article(BEFORE + f'<div class="{label}">{PARAGRAPH}</div>' + AFTER)
            with self.subTest(label=label):
                self.assertNotIn(("linked_prose",), [d.reasons for d in evaluate(doc).decisions])
        for tag in ("header", "nav", "form", "footer", "aside", "figure", "blockquote", "table"):
            doc = article(BEFORE + f"<{tag}>{PARAGRAPH}</{tag}>" + AFTER)
            with self.subTest(tag=tag):
                self.assertNotIn(("linked_prose",), [d.reasons for d in evaluate(doc).decisions])

    def test_keep_duplicate_and_language_checks_in_effect(self):
        repeated = article(BEFORE + PARAGRAPH * 2 + AFTER)
        result = evaluate(repeated)
        self.assertEqual(result.decisions[1].reasons, ("linked_prose",))
        self.assertEqual(result.decisions[2].reasons, ("block_copy",))
        fragment = PARAGRAPH.replace("</p>", " She go home.</p>")
        value = filter_document(article(BEFORE + fragment + AFTER), input_format="html",
                                mode="english", article_body=True)
        self.assertEqual(value.decisions[1].action, "partial")
        self.assertNotIn("She go home.", value.text)
        self.assertIn(CITES[-1], value.text)

    def test_audit_and_replay_do_not_store_target_attributes(self):
        with TemporaryDirectory() as temp:
            doc, output = Path(temp) / "input.html", Path(temp) / "run"
            doc.write_text(article(BEFORE + PARAGRAPH + AFTER), encoding="utf-8")
            summary = run(doc, output, article_body=True)
            self.assertEqual(summary["reasons"]["linked_prose"], 1)
            row = json.loads((output / "audit.jsonl").read_bytes())
            self.assertEqual(row["blocks"][1]["signals"], ["link_heavy"])
            for path in output.iterdir():
                self.assertNotIn(b"-private", path.read_bytes())
            self.assertTrue(verify_run(output, source=doc)["replayed"])


if __name__ == "__main__":
    unittest.main()
