"""Check source attribution on statistical comparisons."""

import unittest

from klaryon import filter_document


INTRO = "".join(
    f"<p>On field visit {n} the research team carried its calibrated equipment to the eastern valley "
    "to sample water from a different spring and track the movement of sediment after the recent storms.</p>"
    for n in range(8)
)
LINKS = "<ul>" + "".join(f'<li><a href="#n{n}">Next section {n}</a></li>' for n in range(20)) + "</ul>"
LEAD = (
    "<p>Four different teams work in the protected area to measure the depth of the water in each basin.</p>"
    "<p>The teams also visit all the springs at night to record changes in the temperature of the soil.</p>"
)
COSTS = (
    "<h2>How much does field equipment cost?</h2>"
    "<p>$4,310 Average field equipment cost for small projects (2022)</p>"
    "<p>$7,414 Average field equipment cost for large projects (2022)</p>"
    '<figcaption>Source: <a href="#survey">Survey of Occupational Resources</a></figcaption>'
)
TR_COSTS = (
    "<h2>Saha çalışmasında ekipman maliyeti</h2>"
    "<p>14.200 TL Küçük projelerde ortalama ekipman maliyeti (2020)</p>"
    "<p>27.600 TL Büyük projelerde ortalama ekipman maliyeti (2020)</p>"
    '<figcaption>Kaynak: <a href="#sonuc">Yıllık Araştırma ve Ölçüm Raporu</a></figcaption>'
)
TEXT = (
    "<p>Estimating the cost of equipment before the field season is essential when preparing for an expedition.</p>"
    "<p>Teams often share the same tools to reduce both the cost of the work and the time spent on repairs.</p>"
)
TR_TEXT = (
    "<p>Bu araştırma sırasında her iki projede yer alan ekipman için bakım ve satın alma fiyatları incelendi.</p>"
    "<p>Her ekibin düzenli olarak kullandığı araçlar için yapılan harcamalar kendi dönemi içinde ele alındı.</p>"
)


def read(cost=COSTS, body=TEXT):
    page = f"<article>{INTRO}{LINKS}{cost}{body}</article>"
    return filter_document(page, input_format="html", article_body=True)


def retained(cost, body=TEXT):
    return [d for d in read(cost, body).decisions if "sourced_estimates" in d.evidence]


class SourcedEstimatesTests(unittest.TestCase):
    def test_keep_figure_pairs_with_the_visible_source(self):
        for costs, context in ((COSTS, TEXT), (TR_COSTS, TR_TEXT)):
            found = retained(costs, context)
            self.assertEqual([d.reasons for d in found],
                             [("record_field",), ("record_field",), ("annotated_reference",)])
            self.assertTrue(all(d.action == "keep" for d in found))
            self.assertTrue(all(d.kept_text == d.block.text for d in found))
            self.assertLess(read(costs, context).text.index(found[0].kept_text),
                            read(costs, context).text.index(found[2].kept_text))

    def test_incomplete_and_incomparable_figures_stay_out(self):
        for section in (
            COSTS.replace("2022", "2021", 1),
            COSTS.replace("Average", "Median", 1),
            COSTS.replace("$", "€", 1),
            COSTS.replace("small", "large"),
            COSTS.replace("4,310", "7,414"),
            COSTS.replace("Source:", "Offers:"),
            COSTS.replace("figcaption", "div"),
            COSTS.replace("How much does field equipment cost?", "How long is a holiday?"),
            COSTS.replace("Average field", "Average <code>field</code>", 1),
            COSTS.replace("small projects", "no small projects"),
            COSTS.replace("Average field", "Average limited offer for", 1),
            COSTS.replace("Occupational", "Discount"),
            COSTS.replace("$4,310", '<a href="#item">$4,310</a>'),
            COSTS.replace("<figcaption>", "</article><article><figcaption>"),
        ):
            with self.subTest(section=section[:108]):
                self.assertFalse(retained(section))

    def test_check_both_languages_for_advertising_and_missing_support(self):
        for context in (TEXT.replace("before the", "before the sale ends this"),
                        TEXT.replace("before the", "now. Buy before the"),
                        LEAD):
            self.assertFalse(retained(COSTS, context))
        for extra in ("Hemen sipariş verin.", "Şimdi satın alın.", "Bültenimize abone olun."):
            context = TR_TEXT.replace("incelendi.", "incelendi. " + extra)
            self.assertFalse(retained(TR_COSTS, context))
        self.assertFalse(retained(TR_COSTS.replace("Küçük", "İndirimli küçük"), TR_TEXT))
        self.assertFalse(retained(TR_COSTS.replace("projelerde", "projelerde yoktur"), TR_TEXT))
