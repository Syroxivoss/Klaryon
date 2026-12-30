"""Recover a signed introductory paragraph across discarded navigation links."""

import unittest

from klaryon import filter_document


TITLE = "Inspectors revisit coastal habitats"
SUMMARY = "Winter storms exposed damage to the northern harbour wall and destroyed several nesting platforms near the estuary"
BODY = (
    "<p>Researchers documented the damage to the harbour wall during their first inspection of the coast following the storms.</p>"
    "<p>The nesting platforms near the estuary had been installed last year to help the birds return after the floods.</p>"
)
TR_TITLE = "Kuşların yaşam alanları yeniden incelendi"
TR_SUMMARY = "Kış fırtınaları kuzey kıyısındaki liman duvarında hasar oluşturdu ve eski iskele çevresindeki yuvaları yerinden söktü"
TR_BODY = (
    "<p>Kuzey kıyısındaki liman duvarında oluşan hasar, sabah saatlerinde bölgeye gelen araştırma ekibi tarafından kayda geçirildi.</p>"
    "<p>Eski iskele çevresindeki yuvaları onarmak için bu hafta boyunca gönüllülerden destek alınması ve bölgenin yeniden incelenmesi bekleniyor.</p>"
)


def story(title=TITLE, deck=SUMMARY, author="Eden Grey", date="Published: 21 Dec 2024", body=BODY):
    return (
        f"<main><h1>{title}</h1><p>{deck}</p>"
        f'<p><a href="/author">{author}</a></p><p>{date}</p>'
        '<p><a href="/archive">Full archive</a></p><p><a href="/pics">Photo gallery</a></p>'
        f"{body}</main>"
    )


def read(source):
    return filter_document(source, input_format="html", article_body=True)


class SignedDeckTests(unittest.TestCase):
    def test_restore_only_article_summary_across_discarded_tools(self):
        local = story(TR_TITLE, TR_SUMMARY, "Deniz Yıldız", "Yayın tarihi 22 Aralık 2024", TR_BODY)
        for source, opening in ((story(), SUMMARY), (local, TR_SUMMARY),
                                (story(date="Published Dec 21, 2024"), SUMMARY),
                                (story(date="Published: 2024-12-21"), SUMMARY)):
            with self.subTest(opening=opening):
                out = read(source)
                self.assertEqual(out.decisions[1].reasons, ("standfirst",))
                self.assertTrue(out.text.startswith(opening + "\n\n"))
                self.assertNotIn("Photo gallery", out.text)
                self.assertNotIn("2024", out.text)

    def test_require_real_metadata_and_corroboration_in_two_distinct_paragraphs(self):
        first = BODY.split("</p>")[0] + "</p>"
        for source in (
            story(date="Published: 29 February 2023"), story(date="Published: 31 Haziran 2023"),
            story(date="Published: 2023/31/31"), story(date="2024"), story(date="Published: 2024-12-21 Open"),
            story(author="Read more"), story(author="Eden 9001"), story(author="staff@example.org"),
            story(deck="Subscribe now. " + SUMMARY), story(deck="Reklam " + SUMMARY),
            story(deck=SUMMARY + "…"), story(deck=TR_SUMMARY), story(body=first + first),
            story(body=first + TR_BODY), story(body="<article>" + BODY + "</article>"),
            story().replace("Photo gallery</a>", "Photo gallery</a> <code>code</code>"),
            story().replace('<a href="/author">Eden Grey</a>', 'Eden Grey'),
            story().replace("Winter storms", "<code>Winter storms</code>"),
        ):
            with self.subTest(source=source):
                self.assertFalse(any(d.reasons == ("standfirst",) for d in read(source).decisions))

    def test_partial_or_complete_copies_do_not_repeat(self):
        out = read(story(body=BODY + "<p>" + SUMMARY + ".</p>"))
        self.assertEqual(out.text.count(SUMMARY), 1)
