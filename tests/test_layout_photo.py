"""A caption in a separate picture table before a story title."""

import unittest

from klaryon import filter_document
from klaryon.html import extract_html


SUBJECT = "Harbor entrance"
LABEL = "The harbor entrance in early spring, 12 years after the opening. (Credit: Mira Vale)"
IMAGE = f'<img src="photo.jpg" alt="{SUBJECT}">'
PHOTO = f'<table role="presentation"><tr><td>{IMAGE}<div>{LABEL}</div></td></tr></table>'
TITLE = "<h1>News from the coast</h1>"
CREDIT = '<p class="byline">By the harbor team.</p>'
BODY = (
    "<p>The local council reviewed plans to restore the row of small sheds near the eastern channel.</p>"
    "<p>Workers examined the remaining stones and recorded their positions before starting the repairs.</p>"
    "<p>At the entrance to the village the residents planted a garden to mark the occasion.</p>"
)


def page(inner=PHOTO, rest=TITLE + CREDIT + BODY):
    return f'<table width="80%" cellpadding="2"><tr><td>{inner}{rest}</td></tr></table>'


def read(source, **opts):
    return filter_document(source, input_format="html", article_body=True, **opts)


def captions(source, **opts):
    return [d.block.text for d in read(source, **opts).decisions
            if d.action == "review" and d.reasons == ("article_caption",)]


class CoverTableTests(unittest.TestCase):
    def test_photo_before_the_story(self):
        for picture in (
            PHOTO, PHOTO.replace("div", "p"), PHOTO.replace('role="presentation"', 'align="center" width="500"'),
            PHOTO.replace("<tr>", "<tbody><tr>").replace("</tr>", "</tr></tbody>"),
        ):
            with self.subTest(picture=picture):
                source = page(picture)
                self.assertEqual(captions(source), [LABEL])
                self.assertEqual(read(source).text, read(page("")).text)
                self.assertIn(LABEL, filter_document(source, input_format="html").text)
                for article in (False, True):
                    self.assertEqual(extract_html(source, article_body=article)[0].text, LABEL)

    def test_visible_credit_in_the_caption(self):
        for prefix in ("Fotoğraf", "Photo", "Crédit", "Crédito", "Foto", "Bild"):
            label = LABEL.replace("Credit", prefix)
            self.assertEqual(captions(page(PHOTO.replace(LABEL, label))), [label])
        for body in (
            "A separate statement. " + LABEL, LABEL + " More.", LABEL.split(" (")[0], LABEL.replace("Mira Vale", ""),
            LABEL.replace("Credit", "Price"), LABEL.replace("entrance", "office"),
            LABEL.replace("Mira Vale", "desk@example.org"), LABEL.replace("harbor", "<q>harbor</q>"),
        ):
            with self.subTest(body=body):
                self.assertEqual(captions(page(PHOTO.replace(LABEL, body)), mask_contacts=False), [])

    def test_ordinary_data_and_mixed_layouts_stay_in_place(self):
        for picture in (
            PHOTO.replace('role="presentation"', 'role="grid"'), PHOTO.replace('role="presentation"', ""),
            PHOTO.replace("<tr>", "<tr><th>Year</th>"), PHOTO.replace("<table", '<table summary="Row">'), PHOTO.replace("<td>", '<td headers="key">'),
            PHOTO.replace("<td>", '<td colspan="2">'), PHOTO.replace("</tr>", "<td>Other</td></tr>"),
            PHOTO.replace("<tr>", "<tr><td>Year</td></tr><tr>"), PHOTO.replace("<div>", "More<div>"),
            PHOTO.replace("</div>", "</div><div>More</div>"), PHOTO.replace("<div>", "<div hidden>"),
            PHOTO.replace("<div>", '<div role="button">'), PHOTO.replace("<img", "<img hidden"),
            PHOTO.replace("<img", '<img role="none"'), PHOTO.replace(IMAGE, IMAGE + IMAGE),
            PHOTO.replace(IMAGE, ""), PHOTO.replace(IMAGE, f'<a href="#more">{IMAGE}</a>'),
            PHOTO.replace(SUBJECT, "Another view"), PHOTO.replace('src="photo.jpg"', ""),
            PHOTO.replace("</td>", ""), PHOTO.replace("</tr>", ""), PHOTO.replace("</table>", ""),
            PHOTO.replace("<div>", "<div><code>").replace("</div>", "</code></div>"),
        ):
            with self.subTest(picture=picture):
                self.assertEqual(captions(page(picture)), [])
        sample = PHOTO.replace("presentation", "table")
        self.assertIn(LABEL, read(page(sample)).text)

    def test_title_author_and_three_independent_paragraphs_in_same_cell(self):
        for story in (
            BODY, CREDIT + BODY, TITLE + BODY, TITLE + CREDIT, TITLE + CREDIT + "<p>Text</p>" * 6,
            TITLE + BODY + CREDIT, "</td><td>" + TITLE + CREDIT + BODY,
            TITLE + CREDIT + BODY.replace("The local council reviewed plans to restore", "See"),
            "<h2>Other section</h2>" + TITLE + CREDIT + BODY,
        ):
            with self.subTest(story=story):
                self.assertEqual(captions(page(rest=story)), [])
        self.assertEqual(captions(page().replace('width="80%"', 'role="table"')), [])
        self.assertEqual(captions(page()[:-8]), [])

    def test_matching_short_function_words_is_insufficient(self):
        picture = PHOTO.replace(SUBJECT, "and the river").replace(LABEL, "The sky and hills at dawn. (Photo: Lee)")
        self.assertEqual(captions(page(picture)), [])

    def test_text_attributes_stay_private(self):
        source = page(PHOTO.replace(SUBJECT, "unique-token Harbor entrance"))
        self.assertEqual(captions(source), [LABEL])
        self.assertNotIn("unique-token", repr(read(source)))
