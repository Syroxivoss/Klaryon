"""Compact publication rows and image credits need matching local structure."""

from dataclasses import replace
import unittest

from klaryon import filter_document
from klaryon.html import extract_html


HEADING = '<p class="title">Old port gets a new ferry</p>'
BYLINE = ('<small><b>2016-02-29</b> - Published by: Field Desk - Category: '
          '<a href="/local">Local</a> - Tags: <a href="/ships">ships</a>, '
          '<a href="/water">water</a></small>')
INTRO = ("<p>Foot passengers can board the new ferry on the north side of the river from next week. "
         "The crossing will be free until the end of June.</p>")
LAST = "<p>The old landing is still open to the small boats that carry visitors along the river.</p>"
PHOTO = '<p><a href="/boats"><img alt="Deck" src="/deck"></a></p>'
GALLERY = PHOTO + PHOTO.replace("Deck", "Sail")
RIGHTS = "<p><em>View of the marina from the western shore © River Museum, 2014</em></p>"


def story(heading=HEADING, credit=BYLINE, body=INTRO, tag="div"):
    return f"<{tag}>{heading}{credit}{body}</{tag}>"


def decisions(html, reason="article_metadata", **options):
    result = filter_document(html, input_format="html", article_body=True, **options)
    return [d.block.text for d in result.decisions if d.action == "review" and d.reasons == (reason,)]


class CompactPrintTests(unittest.TestCase):
    def test_localized_dates_and_labeled_linked_fields(self):
        for tag in ("div", "main", "article"):
            for date, author, section, tags in (
                ("2016-02-29", "Published by", "Category", "Tags"),
                ("29.02.2020", "Yazar", "Kategori", "Etiketler"),
                ("28/02/2019", "Publicado por", "Categoria", "Etiquetas"),
                ("10/31/2024", "Publié par", "Catégorie", "Mots-clés"),
            ):
                with self.subTest(tag=tag, author=author):
                    record = BYLINE.replace("2016-02-29", date).replace("Published by", author)
                    record = record.replace("Category", section).replace("Tags", tags)
                    for title in (HEADING, "<h1>The river and the harbor</h1>"):
                        doc = story(title, record, tag=tag)
                        expected = extract_html(record)[0].text
                        self.assertEqual(decisions(doc), [expected])
                        self.assertIn(expected, filter_document(doc, input_format="html").text)
                        self.assertNotIn(expected, filter_document(doc, input_format="html", article_body=True).text)
                        self.assertEqual([replace(b, article=None) for b in extract_html(doc, article_body=True)],
                                         extract_html(doc))

    def test_incomplete_fields_or_prose_do_not_make_a_byline(self):
        for record in (
            BYLINE.replace("small", "strong"), BYLINE.replace("2016", "2017"),
            BYLINE.replace("2016-02-29", "12/32/2017"), BYLINE.replace("Published by", "Witness"),
            BYLINE.replace("Field Desk", ""), BYLINE.replace("Category", "Costs"),
            BYLINE.replace("Tags", "See also"), BYLINE.replace("Field Desk", "desk@example.org"),
            BYLINE.replace("Desk", "<code>Desk</code>"), BYLINE.replace("Desk", "<i>Desk 12</i>"),
            BYLINE.replace("href", "id"), BYLINE.replace("water</a>", "water</a> were studied"),
            "In the report " + BYLINE, BYLINE + " the authors wrote.", "<aside>" + BYLINE + "</aside>",
            BYLINE.replace('href="/local"', 'role="button" href="/local"'),
        ):
            self.assertEqual(decisions(story(credit=record), mask_contacts=False), [])
        for doc in (story(heading=""), story(heading="<p>News report</p>"),
                    story(heading="<div>" + HEADING + "</div>"),
                    story(heading=HEADING + "<p>Notice</p>"), story(body="<p>A brief note.</p>"),
                    story(body=LAST), story(tag="aside"), story(heading=HEADING.replace("title", "subtitle"))):
            self.assertEqual(decisions(doc), [])

    def test_gallery_caption_needs_italic_credit_and_date(self):
        for tag in ("main", "article", "div"):
            for italic in ("em", "i"):
                text = RIGHTS.replace("<em>", f"<{italic}>").replace("</em>", f"</{italic}>")
                doc = story("", "", INTRO + GALLERY + text + LAST, tag)
                expected = extract_html(text)[0].text
                self.assertEqual(decisions(doc, "article_caption"), [expected])
                self.assertIn(expected, filter_document(doc, input_format="html").text)
                self.assertEqual([replace(b, article=None) for b in extract_html(doc, article_body=True)],
                                 extract_html(doc))

    def test_keep_unique_information_or_uncertain_picture_boundaries(self):
        for pictures in (
            "", PHOTO, "<div>" + GALLERY + "</div>", PHOTO + "<div>" + PHOTO + "</div>",
            PHOTO + PHOTO.replace("img", "img hidden"), PHOTO + "<p>Note</p>" + PHOTO,
            GALLERY.replace("<img", '<img role="presentation"'), GALLERY.replace("</a>", ""),
        ):
            doc = story("", "", INTRO + pictures + RIGHTS + LAST)
            self.assertEqual(decisions(doc, "article_caption"), [])
        for credit in (
            RIGHTS.replace("em>", "span>"), RIGHTS.replace("View", "View 12"),
            RIGHTS.replace("View", "No view"), RIGHTS.replace("View", "<q>View</q>"),
            RIGHTS.replace("©", ""), RIGHTS.replace("2014", "last year"),
            RIGHTS.replace("River", "desk@example.org"), RIGHTS.replace("2014", "2014 in our report"),
            RIGHTS.replace("<p>", "<p>Other observations. "),
        ):
            doc = story("", "", INTRO + GALLERY + credit + LAST)
            self.assertEqual(decisions(doc, "article_caption", mask_contacts=False), [])
        for body in (INTRO + GALLERY + RIGHTS, GALLERY + RIGHTS + LAST, INTRO + GALLERY + RIGHTS + INTRO):
            self.assertEqual(decisions(story("", "", body), "article_caption"), [])
