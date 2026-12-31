"""Regression checks for shortcuts in the HTML reader and immutable observations."""

from itertools import product
import unittest

from klaryon import filter_document
from klaryon.html import html_with_gaps
from klaryon.quality import _observe
from klaryon.types import Block


class ReaderBoundaryTests(unittest.TestCase):
    def test_adjacent_empty_boundaries_do_not_leak_into_text(self):
        before = "The first measurements were taken near the older village."
        after = "Later in the day the rain gauge showed an increase in precipitation."
        for gap, article, math in product((
            "<input>", "<button></button>", "<figure><img></figure>",
            "<abbr><br></abbr>", "<p>   </p>", '<p><img role="math"></p>',
            "<p><small><i></i></small></p>", '<div><span itemprop="author"></span></div>',
        ), (True, False), (True, False)):
            with self.subTest(gap=gap, article=article, math=math):
                html = f"<article><p>{before}</p>{gap}<div></div><p>{after}</p></article>"
                blocks, missing = html_with_gaps(html, article_body=article, preserve_math=math)
                self.assertEqual([b.text for b in blocks], [before, after])
                self.assertEqual(missing, int(math and 'role="math"' in gap))
                self.assertEqual(blocks[1].math_images, 0)
                self.assertFalse(blocks[1].literal_spans or blocks[1].notation)
                if article:
                    mark = blocks[1].article
                    self.assertFalse(mark.interactive or mark.after_picture or mark.publication)
                else:
                    self.assertIsNone(blocks[1].article)

    def test_suppressed_children_never_reopen_content(self):
        # An SVG is left at HTML content instead, as browsers do (test_svg_breakout).
        for element in ("template", "canvas"):
            for closing in ("</p>", "</div>", "</article>", "</header>"):
                html = (f'<article><div><p>Before.</p><{element}><g><path></path>{closing}'
                        f'<p>Secret text.</p></g></{element}><p>After.</p></div></article>')
                for article in (True, False):
                    blocks, _ = html_with_gaps(html, article_body=article, preserve_math=False)
                    self.assertEqual([b.text for b in blocks], ["Before.", "After."])

    def test_attribute_priority_in_both_regions(self):
        for tag in ("div", "section", "p", "custom-item"):
            for attr, expected in (
                ('itemprop="author"', "article_metadata"),
                ('itemprop="headline datePublished"', "article_title"),
                ('itemprop="articlebody" class="caption"', ""),
                ('class="recommended-stories"', "related_links"),
                ('id="author-bio"', "article_metadata"),
                ('class="staff-author-biography"', "article_bio"),
                ('class="image_caption"', "article_caption"),
                ('class="buttons-share"', "article_share"),
                ('class="promoListing"', "article_promotion"),
            ):
                with self.subTest(tag=tag, attr=attr):
                    html = f"<article><{tag} {attr}><p>Observations at noon.</p></{tag}></article>"
                    if tag == "p":
                        html = f"<article><p {attr}>Observations at noon.</p></article>"
                    blocks, _ = html_with_gaps(html, article_body=True, preserve_math=False)
                    self.assertEqual(blocks[0].article.hint, expected)
                    blocks, _ = html_with_gaps(html, article_body=False, preserve_math=False)
                    self.assertIsNone(blocks[0].article)

    def test_existing_offsets_only_survive_unchanged_prose(self):
        source = Block("alpha+beta", math_images=1, math_image_offsets=(6,))
        observation = _observe(source, True)
        self.assertIs(observation.block, source)
        self.assertEqual(observation.block.math_image_offsets, (6,))
        for text, span, start, clean, expected in (
            ("Cafe\u0301 kWh", (6, 9), 5, "Café kWh", (5, 8)),
            ("Ask user@example.org for m/s.", (25, 28), 21, "Ask [EMAIL] for m/s.", (16, 19)),
        ):
            source = Block(text, literal_spans=(span,), math_images=1, math_image_offsets=(start,))
            observed = _observe(source, True).block
            self.assertEqual((observed.text, observed.literal_spans), (clean, (expected,)))
            self.assertEqual(observed.math_image_offsets, ())
            self.assertEqual((source.text, source.math_image_offsets), (text, (start,)))

    def test_math_without_article_marks_keeps_its_group(self):
        source = ('<p>Read <span class="inline-formula"><math><mi>t</mi></math>'
                  '<img role="math"></span> as the duration of one cycle.</p>')
        for article in (True, False):
            result = filter_document(source, input_format="html", article_body=article, preserve_math=True)
            self.assertEqual(result.text, "Read t as the duration of one cycle.")
            self.assertEqual(result.decisions[0].block.math_images, 0)
            self.assertEqual(result.decisions[0].block.notation, ("mathml",))
