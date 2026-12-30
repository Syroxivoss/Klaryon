"""Test recovery of a separate summary above a photograph in the same article."""

import unittest

from klaryon import filter_document
from klaryon.quality import comparison_decisions


TITLE = "<h1>Stations along a winding stream</h1>"
SUMMARY = "The survey found no traces of flooding near the northern station despite heavy rainfall during the previous week."
TAG = f"<h2>{SUMMARY}</h2>"
LABEL = '<p class="entry-summary">' + SUMMARY.rstrip(".") + "</p>"
CREDIT = '<p class="byline"><a href="/team">By the field team</a></p>'
PHOTO = '<figure><figcaption>The field station seen from the hillside</figcaption></figure>'
FIRST = "<p>Records from the northern station indicate a steady decline in water levels throughout the survey.</p>"
LAST = "<p>After the heavy rainfall ended, the researchers marked the highest level observed during the storm.</p>"
BODY = FIRST + LAST


def page(deck=TAG, gap=PHOTO, body=BODY, title=TITLE):
    return f"<article><header>{title}{deck}{gap}</header>{body}</article>"


def read(source, **options):
    return filter_document(source, input_format="html", article_body=True, **options)


def selected(result):
    return [d for d in result.decisions if d.reasons == ("standfirst",)]


class CaptionedSummaryTests(unittest.TestCase):
    def test_complete_heading_can_precede_a_caption(self):
        for gap in (PHOTO, CREDIT + PHOTO):
            src = page(gap=gap)
            result = read(src)
            self.assertEqual([d.kept_text for d in selected(result)], [SUMMARY])
            self.assertEqual(result.text, SUMMARY + "\n\n" + read(page(deck="", gap="")).text)
            self.assertEqual(comparison_decisions(src, "html")[2], result.decisions)
            self.assertEqual(result.text, read(src, preserve_math=True).text)
            self.assertFalse(selected(filter_document(src, input_format="html")))

    def test_missing_terminal_requires_a_label_credit_and_caption(self):
        result = read(page(LABEL, CREDIT + PHOTO))
        self.assertEqual([d.kept_text for d in selected(result)], [SUMMARY.rstrip(".")])
        self.assertIn("no_terminal", selected(result)[0].evidence)
        for html in (page(LABEL), page(LABEL, CREDIT), page(TAG.replace(".</h2>", "</h2>"), CREDIT + PHOTO),
                     page(LABEL.replace(' class="entry-summary"', ""), CREDIT + PHOTO),
                     page(TAG.replace("h2", "p")), page(gap=CREDIT), page(gap="")):
            self.assertFalse(selected(read(html)))

    def test_needs_two_distinct_supporting_paragraphs_in_the_same_story(self):
        other = "<p>Two more teams walked along the railway and mapped all of the bridges in the surrounding valley.</p>"
        for body in (other + LAST, FIRST + other, FIRST + FIRST, FIRST + other + other,
                     FIRST + "</article><article>" + LAST, "<aside>" + BODY + "</aside>"):
            with self.subTest(body=body):
                self.assertFalse(selected(read(page(body=body))))

    def test_one_shared_word_in_an_unrelated_paragraph_is_insufficient(self):
        unrelated = (
            "<p>The city library opened a display of rare paintings collected during archaeological expeditions.</p>"
        )
        self.assertFalse(selected(read(page(body=unrelated + LAST))))

    def test_credit_and_caption_must_not_contain_actions(self):
        for gap in (PHOTO + CREDIT, PHOTO.replace("The field", "Subscribe to the field"),
                    CREDIT + "<p>Sign up today</p>" + PHOTO, PHOTO.replace("hillside", "staff@example.org"),
                    PHOTO.replace("field station", '<a href="/any">field station</a>'),
                    PHOTO.replace("hillside", "<code>hillside</code>")):
            self.assertFalse(selected(read(page(gap=gap))))

    def test_does_not_promote_a_teaser_or_quoted_example(self):
        for fragment in ("Read more at https://example.org", "Subscribe now", "Contact us",
                         "<code>The survey</code>", "<q>The survey</q>", "The survey team, staff@example.org",
                         '<a href="/topic">The survey</a>'):
            with self.subTest(fragment=fragment):
                src = page(TAG.replace("The survey", fragment))
                self.assertFalse(selected(read(src)))
                self.assertFalse(selected(read(src, mask_contacts=False)))
        self.assertFalse(selected(read(page(TAG.replace("week.", "week…")))))

    def test_reworded_copy_does_not_repeat_a_nearly_identical_lead(self):
        for duplicate in (SUMMARY.upper(), SUMMARY.replace("week", "month"),
                          SUMMARY.replace("The survey", "Researchers")):
            self.assertFalse(selected(read(page(body=BODY + f"<p>{duplicate}</p>"))))

    def test_keeps_a_qualifier_and_numbers_exactly(self):
        deck = SUMMARY.replace("flooding", "flooding in 2024")
        result = read(page(TAG.replace(SUMMARY, deck)))
        self.assertEqual([d.kept_text for d in selected(result)], [deck])
        self.assertTrue(result.text.startswith(deck))
        self.assertNotIn("field team", result.text)

    def test_turkish_words_support_the_summary_without_rewriting_it(self):
        sentence = "Kuzeydeki istasyon geçen hafta yoğun yağış nedeniyle ölçümlere ara vermedi ve bütün kayıtlar zamanında yayımlandı."
        body = (
            "<p>Yağış miktarı değişirken kuzeydeki istasyon ekibi bütün göstergeleri yeniden kontrol etti ve kayıtları inceledi.</p>"
            "<p>Uzmanlar geçen hafta başlayan ölçümlere devam ederken günlük kayıtlar merkezde bir araya getirildi.</p>"
        )
        src = page(f"<h2>{sentence}</h2>", PHOTO, body, "<h1>Kuzey istasyonundan yeni bilgiler</h1>")
        self.assertEqual([d.kept_text for d in selected(read(src))], [sentence])
