"""Marketing callouts require evidence stronger than a price or funding disclosure."""

import unittest

from klaryon import filter_document, filter_markdown


PRE = "<p>A weather survey on the hillside tracked the changing conditions at a number of different altitudes over the winter.</p>"
POST = "<h2>Soil composition</h2><p>We also collected samples along the river to learn which minerals were still present after the seasonal flooding.</p>"

EN = """
<h3>Choose a notebook for your next trip</h3>
<p>Support our publication with <a href="/source">Birch</a>. We earn a small commission when you purchase an item through our links.</p>
<p>Birch offers a wide selection of notebooks.</p>
<p>The <strong>Light range</strong> costs $20 for the pocket edition. Visit <a href="/source">the catalogue</a> to find the right size for your next journey.</p>
<p>The <strong>Field range</strong> starts at $35 and comes with a heavier cover for long trips in the mountains.</p>
<p><strong>Check out Birch and explore </strong><a href="/source">Birch Notebooks</a></p>
"""
TR = """
<h3>Yeni defterleri keşfedin</h3>
<p>Bu defterlere <a href="/source">Kavak</a> üzerinden ulaşabilirsiniz. Bağlantımızdan satın aldığınız ürünler için komisyon kazanıyoruz.</p>
<p>Kavak farklı boyutlarda defterler sunuyor.</p>
<p><strong>Gezi defteri</strong> 250 TL fiyatıyla hafif bir kapağa sahiptir. Diğer ölçüler için <a href="/source">seçenekleri inceleyin</a>.</p>
<p><strong>Saha defteri</strong> daha kalın kapağı sayesinde uzun yolculuklarda kullanılabilir ve 350 TL fiyatıyla sunulur.</p>
<p><strong>Kavak ürünlerini inceleyin </strong><a href="/source">Kavak Defterleri</a></p>
"""


def page(panel, *, before=PRE, after=POST):
    return f"<article>{before}<div>{panel}</div>{after}</article>"


def marked(source):
    result = filter_document(source, input_format="html", article_body=True)
    return [d for d in result.decisions if "article_promotion_group" in d.evidence]


class AffiliateSectionTests(unittest.TestCase):
    def test_review_bounds_in_both_languages_and_no_destination_in_output(self):
        for text, name in ((EN, "Birch"), (TR, "Kavak")):
            source = page(text)
            removed = marked(source)
            self.assertEqual([d.block.kind for d in removed], ["heading"] + ["paragraph"] * 5)
            self.assertTrue(all(d.action == "review" and d.reasons == ("article_promotion",) for d in removed))
            self.assertIn(name, removed[-1].block.text)
            document = filter_markdown(source)
            self.assertEqual(document.body.text, read_without_offer())
            self.assertNotIn(name, document.markdown)
            self.assertNotIn("/source", repr(document.body))
            self.assertIn(name, filter_document(source, input_format="html").text)

    def test_price_or_disclosure_alone_cannot_exclude_a_product_comparison(self):
        for before, after in (
                ("earn a small commission", "receive feedback"), ("our links", "the park"),
                ("purchase an item", "read about this"), ("$20", "a small fee"),
                ("$35", "thirty units"), ("Check out", "Details about"),
                ("Field range", "Light range"), ("Birch Notebooks", "Other notebooks"),
                ("Check out Birch", "Check out Hazel"), ("Birch Notebooks", "SilverBirch"),
                ("<strong>", "<span>"), ("<h3>", "<p>"), ("<a ", "<a role='button' "),
                ('href="/source"', 'href="/other"'), ("pocket edition.", "pocket edition?"),
                ("pocket edition.", "pocket edition. We tested the cover independently."),
                ("and comes with", "but does not include"), ("pocket edition.", "pocket edition. Researchers disagree."),
                ("Visit ", "Write to info@example.test or visit ")):
            self.assertFalse(marked(page(EN.replace(before, after, 1))), (before, after))

    def test_protect_turkish_claims_different_destinations_and_negative_disclosures(self):
        for before, after in (
                ("kazanıyoruz", "kazanmıyoruz"), ("kazanıyoruz", "almıyoruz"),
                ("sahiptir", "sahiptir, ağırlığı ölçtük"), ("sahiptir", "kalın değildir"),
                ("Kavak ürünlerini inceleyin", "Kavak ürünleri"),
                ('href="/source"', 'href="/guide"'), ("350 TL", "350 sayfa")):
            self.assertFalse(marked(page(TR.replace(before, after, 1))), (before, after))

    def test_an_article_itself_or_a_continuing_section_is_not_a_callout(self):
        for source in (page(EN, before=""), page(TR, after=""), page(EN, before="<p>Related items:</p>"),
                       page(TR, after=PRE), page(EN + PRE), page(EN + "<p>A caveat.</p>"),
                       page(EN).replace("</div>", ""), page(EN).replace("<div>", "<div hidden>"),
                       page(EN).replace("<div>", '<div onclick="choose()">'),
                       page(EN).replace("Visit ", "Visit <input>"),
                       page(EN).replace("<h3>", "<blockquote><h3>").replace("</h3>", "</h3></blockquote>")):
            self.assertFalse(marked(source), source)


def read_without_offer():
    return filter_document(page(""), input_format="html", article_body=True).text
