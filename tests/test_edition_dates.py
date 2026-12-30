"""Distinguish editorial dates above a story from its actual chronology."""
import unittest

from klaryon import filter_document, filter_markdown


LEAD = "A group of local students set out to find out how many people used the library outside school hours."
A = "On a rainy Wednesday in April the team observed more than fifty visitors taking books off the shelves."
B = "The number of visitors increased during the following week when students returned from the holiday."
TR = (
    "Yerel okulun öğrencileri geçen yıl ders saatleri dışında kütüphaneye gelen okuyucuların sayısını araştırmaya karar verdi.",
    "İlk hafta boyunca okuma salonunda kalan öğrenciler, ödünç alınan kitapların sayısını her gün dikkatle not etti.",
    "İkinci hafta öğrencilerin yaz tatilinden dönmesiyle birlikte ziyaretçi sayısında önemli bir artış gözlendi.",
)


def report(tr=False, separator="|"):
    by, published, updated = ("Yazan Deniz Akın", "Yayın tarihi 4 Şubat 2024", "Güncellendi 11 Mart 2024") if tr else (
        "By Avery Moss", "Published: Feb 04, 2024", "Updated: Mar 11, 2024")
    title = "Kütüphanedeki ilk araştırmanın sonuçları" if tr else "Students count visits to their library"
    lead, a, b = TR if tr else (LEAD, A, B)
    return (f'<main><h1>{title}</h1><p>{lead}</p><div><a href="/writer">{by}</a></div>'
            f'<div>{separator}<p>{published}</p>{separator}<p>{updated}</p></div>'
            f'<section><p>{a}</p><p>{b}</p></section></main>')


def metadata(source):
    result = filter_document(source, input_format="html", article_body=True)
    return [d.block.text for d in result.decisions
            if d.reasons == ("article_metadata",) and "publisher_notice" in d.evidence]


class EditionTests(unittest.TestCase):
    def test_adjacent_release_and_revision_dates_stay_in_review(self):
        for tr in (False, True):
            for separator in ("|", "•", "·", "–"):
                source = report(tr, separator)
                with self.subTest(tr=tr, separator=separator):
                    result = filter_markdown(source)
                    self.assertEqual(result.body.text, "\n\n".join(TR if tr else (LEAD, A, B)))
                    self.assertNotIn("2024", result.markdown)
                    self.assertIn("2024", " ".join(metadata(source)))
                    self.assertNotIn(separator, result.markdown)
                    self.assertIn("2024", filter_document(source, input_format="html").text)

    def test_ambiguous_or_reversed_dates_and_missing_author_are_protected(self):
        for before, after in (
            ("Feb 04", "Feb 30"), ("Feb 04", "May 04"), ("Mar 11", "Abc 11"), ("Mar 11", "Mar 32"),
            ("By Avery Moss", "Sign up here"), ("By Avery Moss", "By One"), ("Updated:", "Event:"),
            ("Published:", "Results:"), ("2024</p>|", "2024</p>*"), ("<h1>", "<h2>"), (B, A),
            ("Feb 04, 2024", "04/02/2024"), ("Feb 04, 2024", "<code>Feb 04, 2024</code>"),
            ("By Avery Moss", "By staff@example.org"), ("Feb 04, 2024", "Feb 04, 2024 in two cities"),
        ):
            with self.subTest(source=before, replacement=after):
                self.assertFalse(metadata(report().replace(before, after)))
        self.assertFalse(metadata(report().replace("</div><section>", "</div></main><article>")))

    def test_calendar_validation_for_iso_and_leap_days(self):
        dates = report().replace("Feb 04, 2024", "2024-02-29").replace("Mar 11, 2024", "2024-03-12")
        self.assertIn("Updated: 2024-03-12", metadata(dates))
        self.assertFalse(metadata(dates.replace("2024-02-29", "2023-02-29")))
