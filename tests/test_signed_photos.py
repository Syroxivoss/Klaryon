"""A source label needs a visible photograph and independent surrounding text."""
import unittest

from klaryon import filter_document
from klaryon.quality import comparison_decisions


LEAD = "<p>The town's old orchards are providing enough fruit to supply the whole community throughout the summer.</p>"
END = "<p>Volunteers are sending boxes of freshly picked apples to the kitchens of local schools every week.</p>"
TITLE = "<h1>Apples from the valley</h1>"
CAPTION = "Crates of apples at the orchard. Credit: Barbara Brooks"
IMAGE = '<img src="harvest.jpg" alt="Orchard crates">'


def photo(text=CAPTION, image=IMAGE):
    return f"<div><div>{image}</div><p>{text}</p></div>"


def page(content, *, area="article", before=LEAD, after=END):
    return f"<{area}>{TITLE}{before}{content}{after}</{area}>"


def signed(source):
    result = filter_document(source, input_format="html", article_body=True)
    return [d.block.text for d in result.decisions if "signed_photo" in d.evidence]


class SignedPhotoTests(unittest.TestCase):
    def test_source_line_in_review_only_for_article_selection(self):
        for area in ("main", "article"):
            source = page(photo(), area=area)
            result = filter_document(source, input_format="html", article_body=True)
            self.assertEqual(signed(source), [CAPTION])
            item, = (d for d in result.decisions if "signed_photo" in d.evidence)
            self.assertEqual((item.action, item.reasons), ("review", ("article_caption",)))
            self.assertEqual(result.text, filter_document(page("", area=area),
                                                       input_format="html", article_body=True).text)
            self.assertIn(CAPTION, filter_document(source, input_format="html").text)
            self.assertEqual(result.decisions, comparison_decisions(source, "html")[2])
            self.assertNotIn("harvest.jpg", repr(result.decisions))
            self.assertNotIn("Orchard crates", repr(result.decisions))

    def test_standalone_and_turkish_credits(self):
        for label in ("Fotoğraf: Ece Çınar", "Photo credit: Ola Ortiz", "Image: Urban Archive",
                      "Credit: City Archive / Kim Park", "Görsel kaynağı: Deniz Güneş"):
            with self.subTest(label=label):
                self.assertEqual(signed(page(photo(label))), [label])
        text = "Bahçede bekleyen kasalar. Fotoğraf: Ece Çınar"
        image = '<img src="garden.png" alt="Elma kasalar">'
        self.assertEqual(signed(page(photo(text, image))), [text])

    def test_two_distinct_confirmed_siblings_support_a_different_description(self):
        other = "Wind along the orchard lanes. Credit: Lee Rivers"
        unconfirmed = "A very quiet morning. Credit: Lee Rivers"
        good = photo() + photo(other)
        self.assertEqual(signed(page(good + photo(unconfirmed))), [CAPTION, other, unconfirmed])
        self.assertNotIn(unconfirmed, signed(page(photo() * 2 + photo(unconfirmed))))
        self.assertNotIn(unconfirmed, signed(page(good + "<section>" + photo(unconfirmed) + "</section>")))
        self.assertNotIn(unconfirmed, signed(page(photo(unconfirmed))))

    def test_keep_substantive_content_and_uncertain_sources(self):
        texts = (
            "The orchard has 17 crates. Credit: Maya Branch",
            "The orchard does not produce pears. Credit: Maya Branch",
            "Orchard bölgesinde kasa bulunmuyor. Fotoğraf: Ece Çınar",
            "Orchard bahçesinde kasa yok. Fotoğraf: Ece Çınar",
            "The orchard is closed. Please return later. Credit: Maya Branch",
            "How did the orchard survive? Photo: Maya Branch",
            "The orchard spans the valley. Credit: we discuss this below.",
            "The orchard spans the valley. Credit: <a href='/bio'>Maya Branch</a>",
            "The orchard spans the valley. Credit: <code>Maya Branch</code>",
            "Credit: Outstanding", "Credit: Good", "Image: 20 km", "Image: maya@example.com",
        )
        for text in texts:
            with self.subTest(text=text):
                self.assertEqual(signed(page(photo(text))), [])

    def test_image_constraints(self):
        for image in ("", IMAGE * 2, '<a href="/shop">' + IMAGE + "</a>",
                      IMAGE.replace("img ", "img hidden "), IMAGE.replace("img ", 'img width="1" '),
                      IMAGE.replace("img ", 'img role="presentation" '),
                      IMAGE.replace('src="harvest.jpg"', ""), IMAGE.replace("Orchard crates", ""),
                      IMAGE.replace("Orchard crates", "A river in spring")):
            with self.subTest(image=image):
                self.assertEqual(signed(page(photo(image=image))), [])

    def test_local_closed_scope_and_distinct_prose_required(self):
        for source in (page(photo(), after=""), page(photo(), after=LEAD), page(photo(), area="div"),
                       page(f"<div>{IMAGE}<p>{CAPTION}</p>{END}</div>"),
                       page(f"<div><p>{CAPTION}</p>{IMAGE}</div>"),
                       page(f"<div>{IMAGE}</div><div>{CAPTION}</div>"),
                       page(f"<div>{IMAGE}<p>{CAPTION}</p>", after="") + END,
                       page(f"<div>{IMAGE}<article><p>{CAPTION}</p></article></div>")):
            with self.subTest(source=source):
                self.assertEqual(signed(source), [])
