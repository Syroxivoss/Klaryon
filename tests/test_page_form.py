"""Distinguish a site-wide form from an interactive form in article mode."""

from dataclasses import replace
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from experiments.article_body import _changes
from klaryon import filter_document
from klaryon.html import extract_html
from klaryon.pipeline import run

from tests.test_article_body import FIRST, SECOND, THIRD, article


MENU = '<nav><a href="/news">News</a><a href="/sports">Sports</a></nav>'
BODY = f"<h1>Site survey</h1><p>{FIRST}</p><p>{SECOND}</p>"


def wrapped(content=BODY):
    return (
        '<body><form method="post"><input type="hidden" value="private-token">'
        f'{MENU}<section><article>{content}</article></section>'
        '<p>Outside the story.</p><textarea>Private draft.</textarea></form></body>'
    )


class PageFormTests(unittest.TestCase):
    def test_only_article_is_eligible_and_all_text_nodes_stay_accounted_for(self):
        html = wrapped()
        before = filter_document(html, input_format="html")
        self.assertFalse(before.text)
        self.assertFalse(filter_document(html, input_format="html", mode="baseline").text)
        after = article(html)
        self.assertEqual(after.text, FIRST + "\n\n" + SECOND)
        self.assertEqual([d.block.text for d in after.decisions if d.action == "review"],
                         ["Site survey"])
        before_blocks = extract_html(html)
        self.assertEqual([replace(b, article=None) for b in extract_html(html, article_body=True)],
                         before_blocks)
        for d in after.decisions:
            if d.action in {"keep", "review"}:
                self.assertEqual(d.block.region, "article")
                self.assertIn("article_in_page_form", d.evidence)
            else:
                self.assertEqual(d.reasons, ("navigation",))
        transitions = {}
        _changes(before, after, transitions)
        self.assertEqual(transitions, {"drop_to_keep": {"navigation": 2}})

    def test_real_controls_or_editable_text_inside_article_prevent_recovery(self):
        fields = (
            "<input>", "<button>Send</button>", "<select><option>Value</option></select>",
            "<textarea>Private draft.</textarea>", "<label>Name</label>",
            "<fieldset>Answer</fieldset>", "<output>Result</output>",
            "<span role='textbox'>Type here</span>", "<p contenteditable>Editable</p>",
            "<span role='search'>Ask</span>", "<form>Nested</form>",
        )
        for field in fields:
            for content in (field + BODY, BODY + field):
                with self.subTest(field=field):
                    self.assertFalse(article(wrapped(content)).text)

    def test_scope_must_be_explicit_and_closed(self):
        page = wrapped()
        cases = (
            page.replace(MENU, ""),
            page.replace(MENU, "<nav>Unlinked</nav>"),
            page.replace("<form ", "<form role='search' "),
            page.replace("<form ", "<form role='form' "),
            page.replace("</form>", ""),
            page.replace("</article>", ""),
            page.replace("<section>", "<section contenteditable>"),
            page.replace("<section>", "<fieldset>").replace("</section>", "</fieldset>"),
            page.replace("hidden", "PASSWORD"),
            page.replace("<article>", "<article role='textbox'>"),
            page.replace("article>", "div>"),
            page.replace("</section>", f"<article><p>{THIRD}</p></article></section>"),
            page + "<form>Second form</form>",
            page.replace("<form ", "<div role='form' ").replace("</form>", "</div>"),
        )
        for i, html in enumerate(cases):
            with self.subTest(case=i):
                self.assertFalse(article(html).text)

    def test_outside_prose_keeps_the_existing_page_policy(self):
        html = f"<main><p>{THIRD}</p></main>" + wrapped()
        self.assertEqual(article(html).text, THIRD)

    def test_insufficient_or_masked_duplicate_anchors_remain_excluded(self):
        contact = FIRST + " Ask {} for the details."
        for first, second in (
            (FIRST, FIRST), (FIRST, "Short sentence."), (FIRST, ""),
            (FIRST, "<a href='/'>" + SECOND + "</a>"),
            (FIRST, "<span hidden>" + SECOND + "</span>"),
            (FIRST, SECOND + "\x00"), (FIRST, "Repetition " * 36),
            (contact.format("desk@example.org"), contact.format("other@example.org")),
            (contact.format("192.0.2.1"), contact.format("192.0.2.2")),
        ):
            with self.subTest(second=second):
                self.assertFalse(article(wrapped(f"<p>{first}</p><p>{second}</p>")).text)

    def test_masking_and_sentence_review_still_run_on_promoted_prose(self):
        html = wrapped(BODY + f"<p>She go home. {THIRD} Ask desk@example.org.</p>")
        out = article(html, mode="english", review_repeats=True)
        self.assertIn(THIRD, out.text)
        self.assertIn("[EMAIL]", out.text)
        self.assertNotIn("She go home.", out.text)
        self.assertTrue(any(d.review_spans for d in out.decisions))
        self.assertNotIn("desk@example.org", repr(out))

    def test_file_audits_preserve_provenance_and_never_write_controls(self):
        with TemporaryDirectory() as temp:
            src, dest = Path(temp) / "source.html", Path(temp) / "out"
            src.write_text(wrapped(), encoding="utf-8")
            summary = run(src, dest, article_body=True, review_noise=True, audit_near=True,
                          audit_coherence=True, audit_corpus=True, audit_information=True)
            self.assertEqual(summary["written"], 1)
            for path in dest.iterdir():
                data = path.read_bytes()
                for secret in (b"Outside the story.", b"Private draft.", b"private-token"):
                    self.assertNotIn(secret, data)
            audit = json.loads((dest / "audit.jsonl").read_bytes())
            self.assertEqual(sum("article_in_page_form" in b["signals"]
                                 for b in audit["blocks"]), 3)
