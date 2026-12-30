"""Keep the first full description when product names recur in price links."""
import unittest

from klaryon import filter_document, filter_markdown


NAMES = ("Cedar Lamp", "Ridge Desk", "Grove Shelf")
TR_NAMES = ("Sedir Lamba", "Tepe Masa", "Orman Raf")


def story(tr=False):
    parts = (TR_NAMES if tr else NAMES)
    opener = ("Yeni okuma salonunu düzenlemek için üç farklı ürünü satın almadan önce birkaç hafta kullanma fırsatı bulduk."
              if tr else "Our library team tested three pieces of furniture in the new reading room before making a final choice.")
    price = "150 TL 120 TL | Mağaza" if tr else "$30 $24 at Market"
    content = [f"<p>{opener}</p>"]
    for n, name in enumerate(parts):
        sentence = (f"{name} için hazırladığımız notları önceki yıl kullandığımız ekipmanla karşılaştırdık ve bütün "
                    "bulguları dikkatli bir şekilde kaydettik." if tr else
                    f"The {name} was placed in the reading room for a week so that both children and adults could try it "
                    "in the afternoon and tell us how it felt.")
        content.append(f'<p>{name}</p><p><a href="/shop/{n}">{price}</a></p><p>{sentence}</p>')
    return "<article>" + "".join(content) + "</article>"


def names(source):
    return [d.block.text for d in filter_document(source, input_format="html", article_body=True).decisions
            if d.action == "review" and d.reasons == ("article_promotion",) and "repeated_offer" in d.evidence]


class OfferTests(unittest.TestCase):
    def test_full_names_remain_in_their_explanatory_prose(self):
        for tr, labels in ((True, TR_NAMES), (False, NAMES)):
            source = story(tr)
            with self.subTest(tr=tr):
                self.assertEqual(names(source), list(labels))
                page = filter_markdown(source)
                for label in labels:
                    self.assertEqual(page.body.text.count(label), 1)
                    self.assertEqual(page.markdown.count(label), 1)

    def test_do_not_review_unique_names_or_material_headings(self):
        for old, new in (
            ("The Cedar Lamp", "The blue lamp"), ("The Cedar Lamp", "The Cedar Lamps"),
            ("The Cedar Lamp", "The PaleCedar Lamp"), ("The Cedar Lamp", "The Cedar Lamp-Plus"),
            ("The Cedar Lamp", "The Cedar Lamp_Pro"), ("The Cedar Lamp", "The Oak-Cedar Lamp"), ("Cedar Lamp", "Cedar Lamp 12"),
            ("Cedar Lamp", "Never Cedar Lamp"), ("<p>Cedar Lamp</p>", "<h3>Cedar Lamp</h3>"),
            ("<p>Cedar Lamp</p>", "<p><code>Cedar Lamp</code></p>"),
            ("<p>The Cedar Lamp", "<h3>Another list</h3><p>The Cedar Lamp"),
            ("<p>The Cedar Lamp", "</article><article><p>The Cedar Lamp"),
            ("<p>The Cedar Lamp", '<p>The <a href="/specs">Cedar Lamp</a>'),
            ("$30 $24 at Market", "Ask the librarian about this product"),
            ("$30 $24 at Market", "$30 now"), ("$30 $24 at Market", "30 at Market"),
        ):
            with self.subTest(before=old, replacement=new):
                self.assertFalse(names(story().replace(old, new)))
        self.assertFalse(names(story().replace("Market", "Other", 1)))
        self.assertFalse(names(story(True).replace("Orman Raf", "Orman Raf Değil")))
