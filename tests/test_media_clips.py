"""Distinguish repeated media attachments from reported speech and ordinary quotes."""

import unittest

from klaryon import filter_document
from klaryon.quality import comparison_decisions


START = "<p>A group of neighbours returned to the river to observe bird nests and record the damage left behind by the flooding.</p>"
MIDDLE = "<p>Ekibin sabah saatlerinde başladığı inceleme, kuşların yuvalarını korumak amacıyla derenin kuzey kıyısında devam etti.</p>"
END = "<p>The written results will be presented to the town council by the field team when they return from their final visit.</p>"
CLIP = (
    '<blockquote class="social-post"><p>First pictures from the river. '
    '<a href="/video">media.example/v/3123</a></p>'
    '— Delta Society (@delta) <a href="/archive">May 11, 2023</a></blockquote>'
)
SECOND = (
    '<blockquote class="shared-post"><p>Kıyıdan ilk görüntüler burada. '
    '<a href="/image">gallery.example/p/465</a></p>'
    '— Kuş Gözlem Ekibi (@kus) <a href="/tarih">22 Mayıs 2023</a></blockquote>'
)


def story(first=CLIP, second=SECOND, middle=MIDDLE, start=START, end=END):
    return f"<article>{start}{first}{middle}{second}{end}</article>"


def read(page):
    return filter_document(page, input_format="html", article_body=True)


class MediaClipTests(unittest.TestCase):
    def test_move_repeated_captions_with_credits_to_review(self):
        out = read(story())
        self.assertEqual(out.text, read(story("", "")).text)
        first, second = out.review_posts()
        self.assertEqual([len(first), len(second)], [2, 2])
        self.assertIn("Delta Society", first[-1].block.text)
        self.assertIn("Mayıs", second[-1].block.text)
        self.assertTrue(all(d.reasons == ("embedded_post",) for d in first + second))
        baseline, combined, article = comparison_decisions(story(), "html")
        self.assertEqual(article, out.decisions)
        for mode in (baseline, combined):
            self.assertFalse(any("separate_media" in d.evidence for d in mode))

    def test_avoid_reinstating_an_already_suppressed_duplicate_credit(self):
        other = CLIP.replace("First pictures", "A second view").replace("3123", "1224")
        out = read(story(second=other))
        self.assertEqual(out.text, read(story("", "")).text)
        self.assertEqual([len(group) for group in out.review_posts()], [2, 1])
        self.assertTrue(any(d.reasons == ("block_copy",) for d in out.decisions))

    def test_require_surrounding_prose_and_distinct_bodies_in_one_article(self):
        for page in (
            story(first=""), story(second=""), story(middle=""), story(start=""), story(end=""),
            story(second=CLIP), story(first="") + story(second=""),
            story(middle=MIDDLE.replace("devam etti.", "hakkında şunları söyledi.")),
            story(middle=MIDDLE.replace("etti.", "etti:")),
            story(start=START.replace("flooding.", "flooding, the agency said.")),
        ):
            with self.subTest(source=page):
                self.assertFalse(list(read(page).review_posts()))

    def test_preserve_reported_speech_evidence_and_incomplete_cards(self):
        for first in (
            CLIP.replace("First pictures", "They said"),
            CLIP.replace("First pictures", "“First pictures”"),
            CLIP.replace("First pictures", "No pictures"),
            CLIP.replace("First pictures", "Görüntü yok"),
            CLIP.replace("First pictures", "Toplam 18 kuş"),
            CLIP.replace("First pictures", "<code>flock</code>"),
            CLIP.replace("First pictures", "a@example.org"),
            CLIP.replace("social-post", "interview"),
            CLIP.replace("May 11", "April 31"),
            CLIP.replace("media.example/v/3123", "an independent source"),
            CLIP.replace('href="/video"', 'class="source"'),
            CLIP.replace("</blockquote>", ""),
        ):
            with self.subTest(first=first):
                self.assertFalse(list(read(story(first=first)).review_posts()))
