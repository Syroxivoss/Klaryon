"""Component boundaries for opt-in article review."""

from dataclasses import replace
from itertools import product
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from klaryon import filter_document
from klaryon.html import extract_html
from klaryon.pipeline import run
from klaryon.verify import verify_run
from tests.test_article_body import FIRST, SECOND, THIRD, article


LINK = '<h2><a href="page">Read another report</a></h2>'
TEXT = "A second survey analyzed changes in water use in thirty communities last summer."


def body(middle):
    return f"<article><p>{FIRST}</p>{middle}<p>{SECOND}</p><p>{THIRD}</p></article>"


class ComponentTests(unittest.TestCase):
    def test_separate_biographies_and_share_controls_without_changing_blocks(self):
        for markup, reason in [
            (f'<section class="writer-biography"><p>{TEXT}</p></section>', "article_bio"),
            (f'<div class="contributor__bio"><p>{TEXT}</p></div>', "article_bio"),
            (f'<reporter-full-bio><div>{TEXT}</div></reporter-full-bio>', "article_bio"),
            ('<ul class="share_toolbar"><li>Email</li><li>Print</li></ul>', "article_share"),
            ('<div class="inline-share-buttons">Share Copy Save Print</div>', "article_share"),
            ('<div class="entry-header"><p>Filed this morning.</p></div>', "article_header"),
        ]:
            html = body(markup)
            with self.subTest(markup=markup):
                self.assertEqual([replace(b, article=None) for b in extract_html(html, article_body=True)],
                                 extract_html(html))
                result = article(html)
                self.assertEqual(result.text, "\n\n".join((FIRST, SECOND, THIRD)))
                self.assertTrue(any(d.action == "review" and d.reasons == (reason,)
                                    for d in result.decisions))

    def test_one_link_led_promotion_stays_reviewable_and_preserves_neighbors(self):
        for component, mode in product(("promo", "teaser-card", "PreviewBox", "story-preview"),
                                       ("combined", "english")):
            card = f'<section class="{component}">{LINK}<p>{TEXT}</p></section>'
            result = article(body(card), mode=mode, review_repeats=True)
            self.assertEqual(result.text, "\n\n".join((FIRST, SECOND, THIRD)))
            review = [d for d in result.decisions if d.action == "review"]
            self.assertEqual([(d.block.text, d.reasons) for d in review],
                             [("Read another report", ("linked_structure",)),
                              (TEXT, ("article_promotion",))])
            self.assertIn("article_link_box", review[1].evidence)

    def test_rich_or_incomplete_containers_do_not_authorize_review(self):
        for extra in (
            f'<div class="teaser"><p>{TEXT}</p></div>',
            f'<div class="promo"><p>{TEXT}</p>{LINK}</div>',
            f'<div class="preview">{LINK}<p>{TEXT}</p><p>And more.</p><p>Again.</p></div>',
            f'<div class="promo">{LINK}<p>{TEXT}</p><pre>    test()</pre></div>',
            f'<div class="promotion">{LINK}<p>{TEXT}</p></div>',
            f'<div class="writer-biology"><p>{TEXT}</p></div>',
            f'<section class="writer-bio"><p>{TEXT}</p><p>{FIRST}</p><p>{THIRD}</p></section>',
            f'<section class="story-header"><p>{TEXT}</p><p>{THIRD}</p></section>',
            f'<div class="share-toolbar"><p>{TEXT}</p></div>',
            f'<div class="teaser">{LINK}<p itemprop="articleBody">{TEXT}</p></div>',
            f'<div class="teaser" itemprop="articleBody">{LINK}<p>{TEXT}</p></div>',
            f'<div class="story-promo">{LINK}<div id="article-body"><p>{TEXT}</p></div></div>',
            f'<section class="post-header"><main><p>{TEXT}</p></main></section>',
        ):
            with self.subTest(html=extra[:45]):
                source = body(extra)
                self.assertIn(TEXT, article(source).text)
                self.assertEqual(article(source).text, filter_document(source, input_format="html").text)

    def test_existing_peripheral_region_stays_in_review(self):
        source = body(f'<div class="share-buttons"><p>{TEXT}</p></div>')
        for enabled in (True, False):
            result = filter_document(source, input_format="html", article_body=enabled)
            decision = next(d for d in result.decisions if d.block.text == TEXT)
            self.assertEqual((decision.action, decision.reasons), ("review", ("position",)))

    def test_inline_caption_requires_a_visible_image_and_full_text_coverage(self):
        photo = '<span><img src="local.png"></span>'
        label = '<span class="image__caption">The <b>old</b> mill.</span>'
        credit = '<small itemprop="caption">Field team.</small>'
        for markup in (photo + label, label + photo, photo + label + " " + credit):
            source = body("<p>" + markup + "</p>")
            selected = article(source)
            caption = selected.decisions[1]
            self.assertEqual((caption.action, caption.reasons), ("review", ("article_caption",)))
            self.assertIn("The old mill.", caption.block.text)
            self.assertIn(caption.block.text, filter_document(source, input_format="html").text)
            self.assertEqual([replace(b, article=None) for b in extract_html(source, article_body=True)],
                             extract_html(source))

    def test_inline_labels_never_swallow_nearby_facts_or_cross_blocks(self):
        label = '<span class="caption">The water in the river rose overnight.</span>'
        for markup in (
            label, f'<img hidden>{label}', f'<img aria-hidden="true">{label}',
            f'<span hidden><img></span>{label}', f'<img style="display: none">{label}',
            f'The report says <img>{label}', f'<img>{label} A second reading confirmed it.',
            f'<img></p><p>{label}', f'<img><br><br>{label}',
            f'<img>{label.replace("caption", "uncaptioned")}',
            f'<img>{label.replace("caption", "captioning")}',
        ):
            source = body("<p>" + markup + "</p>")
            selected = article(source)
            self.assertIn("rose overnight.", selected.text)
            self.assertEqual(selected.text, filter_document(source, input_format="html").text)

    def test_adjacent_cards_cannot_borrow_a_link_from_each_other(self):
        html = body(f'<section class="promo">{LINK}</section>'
                    f'<section class="promo"><p>{TEXT}</p></section>')
        self.assertIn(TEXT, article(html).text)
        self.assertEqual(article(html).text, filter_document(html, input_format="html").text)

    def test_inline_markup_and_unrelated_scopes_do_not_suppress_body_text(self):
        for tag in ("span", "story-preview", "contributor-bio"):
            html = body(f'<p>The <{tag} class="writer-bio">writer</{tag}> checked '
                        'the original manuscript at the public library.</p>')
            result = article(html)
            self.assertIn("The writer checked", result.text)
            self.assertFalse(any(d.reasons == ("article_bio",) for d in result.decisions))
        for tag in ("blockquote", "pre", "table"):
            html = body(f'<div class="reporter-bio"><{tag}>{TEXT}</{tag}></div>')
            self.assertIn(TEXT, article(html).text)

    def test_only_candidate_or_long_primary_text_preserves_normal_policy(self):
        cases = [
            f'<div class="contributor-bio"><p>{TEXT}</p></div>',
            f'<section class="teaser">{LINK}<p>{TEXT}</p></section>',
            body('<div class="writer-bio">' + " ".join(f"entry{i}" for i in range(260)) + "</div>"),
            body('<section class="teaser">' + LINK +
                 "<p>" + " ".join(f"field{i}" for i in range(300)) + "</p></section>"),
        ]
        for html in cases:
            self.assertEqual(article(html).text, filter_document(html, input_format="html").text)

    def test_audit_retains_masked_component_text_only_in_review(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "input.html"
            source.write_text(body(f'<writer-bio><p>{TEXT} Contact one@example.org.</p>'
                                   '</writer-bio>'), encoding="utf-8")
            out = root / "out"
            run(source, out, article_body=True, audit_corpus=True, audit_near=True)
            self.assertTrue(verify_run(out, source=source)["verified"])
            entry = json.loads((out / "review.jsonl").read_bytes())
            self.assertEqual(entry["reason"], ["article_bio"])
            self.assertIn("[EMAIL]", entry["text"])
            for path in out.iterdir():
                self.assertNotIn(b"one@example.org", path.read_bytes())
                if path.name != "review.jsonl":
                    self.assertNotIn(TEXT.encode(), path.read_bytes())
