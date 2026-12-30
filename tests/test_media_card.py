"""Keep ambiguous quotations and review self-contained media previews together."""

import unittest

from klaryon import filter_document
from klaryon.quality import comparison_decisions


START = (
    "<p>Researchers returned to the coast to count the nesting birds and record the change in water levels.</p>"
    "<p>The survey team installed four new cameras near the main path during the dry season to monitor activity in the area.</p>"
)
END = (
    "<p>After the fieldwork the group sent the new observations to the university for a detailed comparison with previous years.</p>"
    "<p>Results for all five research stations will be summarized in the final report on the state of the estuary.</p>"
)
PREVIEW = (
    '<blockquote class="embedded-post"><p>First images from the harbour at sunrise.'
    '<br><br>View the full gallery here. <a href="/video">media.example/v/48961</a></p>'
    '— Delta Club (@delta) <a href="/posts/91035">May 11, 2023</a></blockquote>'
)


def page(preview, before=START, after=END):
    return f"<article>{before}{preview}{after}</article>"


def read(source):
    return filter_document(source, input_format="html", article_body=True)


class SignedPreviewTests(unittest.TestCase):
    def test_media_stays_reviewable_with_its_signature(self):
        html = page(f"<figure>{PREVIEW}</figure>")
        parsed = read(html)
        self.assertEqual(parsed.text, read(page("")).text)
        group, = parsed.review_posts()
        self.assertEqual(len(group), 3)
        self.assertTrue(all("separate_media" in d.evidence and d.reasons == ("embedded_post",) for d in group))
        self.assertIn("@delta", group[-1].block.text)
        self.assertTrue(all(s not in repr(group) for s in ("/posts/91035", 'href="')))
        baseline, combined, article = comparison_decisions(html, "html")
        self.assertEqual(article, parsed.decisions)
        for decisions in (baseline, combined):
            self.assertFalse(any("separate_media" in d.evidence for d in decisions))

    def test_turkish_credit_and_visible_text(self):
        tr = (PREVIEW.replace("First images from the harbour at sunrise.", "Gün doğumunda limandan ilk görüntüler.")
              .replace("View the full gallery here.", "Galerinin tamamı burada.")
              .replace("May 11, 2023", "11 Mayıs 2023"))
        parsed = read(page(tr))
        self.assertIn("Mayıs", next(parsed.review_posts())[-1].block.text)

    def test_embedded_sources_may_be_the_story(self):
        for source in (
            page(PREVIEW, before=""), page(PREVIEW, after=""), page(PREVIEW * 2),
            page(PREVIEW, before=START.replace("monitor activity in the area.", "hear what the group said.")),
            page(PREVIEW.replace("First images", "They wrote about images")),
            page(PREVIEW.replace("First images", "Araştırmacı açıkladı")),
            page(PREVIEW.replace("First images", "“First images”")),
            page(PREVIEW.replace("First images", "<code>item = 3</code> First images")),
            page(PREVIEW.replace("First images", "Contact staff@example.org for images")),
            page(PREVIEW.replace("embedded-post", "interview")),
            page(PREVIEW.replace("May 11", "February 29")),
            page(PREVIEW.replace("@delta", "agency")),
            page(PREVIEW.replace("media.example/v/48961", "the river measurements")),
            page(PREVIEW.replace('href="/video"', 'aria-hidden="true" href="/video"')),
        ):
            with self.subTest(source=source[:120]):
                parsed = read(source)
                self.assertFalse(list(parsed.review_posts()))
                self.assertFalse(any("separate_media" in d.evidence for d in parsed.decisions))
