"""Pages that are not one article are read by removing furniture and keeping the rest."""

import unittest

from klaryon.quality import Decision, _remainder
from klaryon.types import ArticleMark, Block

PROSE = [
    "Our team plans every project with you first, so the scope, the budget and the schedule are clear before any work begins.",
    "We build native and cross platform apps that load quickly, work offline and keep your data safe on every device you support.",
    "After launch we stay with you, fixing problems the same week they are reported and shipping updates every single month.",
    "Every estimate lists each stage of the work separately, so you can see exactly where your money goes and why it is needed.",
]
PROSE_TR = [
    "Ekibimiz her projeyi önce sizinle planlar, böylece kapsam, bütçe ve takvim işe başlamadan önce herkes için açıkça bellidir.",
    "Hızlı açılan, çevrimdışı çalışan ve verilerinizi desteklediğiniz her cihazda güvende tutan yerel ve çapraz platform uygulamalar yapıyoruz.",
    "Yayından sonra da yanınızdayız, bildirilen sorunları aynı hafta içinde düzeltiyor ve her ay düzenli olarak güncelleme yayınlıyoruz.",
    "Her teklif işin her aşamasını ayrı ayrı listeler, böylece paranızın tam olarak nereye gittiğini ve neden gerektiğini görebilirsiniz.",
]


def d(text, kind="paragraph", region="main", action="keep", reasons=("prose",), link=0.0):
    return Decision(Block(text, kind=kind, region=region, link_ratio=link), action, reasons, ())


def away(text, kind="paragraph", region="main"):
    return d(text, kind, region, "review", ("detached_from_body",))


def page(prose, region="main", extra=()):
    return [
        d("How we work", "heading", region, reasons=("structured",)), d(prose[0], region=region),
        d("What we build", "heading", region, reasons=("structured",)), d(prose[1], region=region),
        d("Industries", "heading", region, "drop", ("link_collection",), link=1.0),
        d("Healthcare", "list", region, "drop", ("link_collection",), link=1.0),
        d("Retail", "list", region, "drop", ("link_collection",), link=1.0),
        away("Support after launch", "heading", region), away(prose[2], region=region),
        away("Clear pricing", "heading", region), away(prose[3], region=region),
        *extra,
    ]


class RemainderTest(unittest.TestCase):
    def test_sections_outside_the_run_are_kept(self):
        for prose in (PROSE, PROSE_TR):
            ds = page(prose)
            self.assertEqual([ds[k].block.text for k in _remainder(ds)],
                             ["Support after launch", prose[2], "Clear pricing", prose[3]])

    def test_an_article_is_left_to_selection(self):
        self.assertEqual(_remainder(page(PROSE, region="article")), [])

    def test_boxes_related_lists_quotes_and_repeated_boxes_stay_out(self):
        review = [away("What our clients say", "heading"), away("Jane Doe"), away("12 Oct 2024"),
                  away("“They were a great team to work with and answered every question we had about the app.”"),
                  away("John Roe"), away("3 Nov 2024")]
        related = [away("Related articles", "heading"), away(PROSE[0].replace("Our team", "This guide"))]
        call = PROSE[1].replace("We build", "Call us and we build")
        boxes = [away("Contact us", "heading"), away(call), away("Contact us", "heading"), away(call)]
        menu = [away("Our services", "heading"), d("App design", region="main", action="review",
                                                   reasons=("detached_from_body",), link=1.0),
                d("Web design", region="main", action="review", reasons=("detached_from_body",), link=1.0)]
        ds = page(PROSE, extra=review + related + boxes + menu)
        kept = {ds[k].block.text for k in _remainder(ds)}
        self.assertIn(PROSE[3], kept)
        for d_ in review + related + boxes + menu:
            self.assertNotIn(d_.block.text, kept)

    def test_a_dated_article_or_a_shop_page_is_left_to_selection(self):
        dated = [d("October 2, 2026", region="main", action="review", reasons=("detached_from_body",))]
        self.assertEqual(_remainder(dated + page(PROSE)), [])
        shop = [d("Add to cart", reasons=("structured",)), d("In stock", reasons=("structured",))]
        self.assertEqual(_remainder(page(PROSE, extra=shop)), [])
        self.assertTrue(_remainder(page(PROSE, extra=shop[:1])))

    def test_dated_posts_and_repeated_author_boxes_stay_out(self):
        posts = [away("Customer stories", "heading"), away("20:41 25 Oct 21"), away(PROSE[0].replace("Our team", "Their team")),
                 away("18:28 14 Apr 21"), away(PROSE[1].replace("We build", "They build"))]
        bio = "Hey, I am Kat, a mother of two who writes about the brands that help me juggle work and family."
        author = [away("About the writer", "heading"), away(bio), away("Writers", "heading"), away(bio)]
        ds = page(PROSE, extra=posts + author)
        kept = {ds[k].block.text for k in _remainder(ds)}
        self.assertIn(PROSE[3], kept)
        for d_ in posts[1:] + author[1:2]:
            self.assertNotIn(d_.block.text, kept)
        ds = page(PROSE) + [d("By Jane Doe", region="main", action="keep", reasons=("structured",))]
        ds[-1] = Decision(Block("By Jane Doe", kind="paragraph", region="main",
                                article=ArticleMark(hint="article_metadata")), "keep", ("structured",), ())
        self.assertEqual(_remainder(ds), [])

    def test_advertisements_offers_and_contact_boxes_stay_out(self):
        ad = [away("Leaders in vein care", "heading"),
              away("Our clinic provides advanced, minimally invasive treatments for every kind of vein problem in the city."),
              away("New clients receive 10% off aesthetic services when mentioning this ad."), away("Now open!")]
        contact = [away("Let us help", "heading"),
                   away("Call us at (919) 277-0150 or fill out this quick form and we will contact you within one day.")]
        sponsored = [away("Sponsored", "heading"),
                     away("A partner explains how their service saves families time and money every single month of the year.")]
        tr = [away("Kliniğimiz", "heading"),
              away("Yeni hastalarımıza ilk muayenede %20 indirim sunuyoruz, kampanya bu ay sonuna kadar geçerlidir ve sınırlıdır."),
              away("Ücretsiz danışmanlık için formu doldurun.")]
        ds = page(PROSE, extra=ad + contact + sponsored + tr)
        kept = {ds[k].block.text for k in _remainder(ds)}
        self.assertIn(PROSE[3], kept)
        for d_ in ad + contact + sponsored + tr:
            self.assertNotIn(d_.block.text, kept)

    def test_a_single_call_to_action_is_kept(self):
        start = [away("Ready to get started?", "heading"),
                 away("Tell us about your project and our team will reply with a plan, a budget and a schedule.")]
        ds = page(PROSE, extra=start)
        self.assertIn(start[1].block.text, {ds[k].block.text for k in _remainder(ds)})

    def test_lists_without_sentences_are_kept(self):
        towns = [away("Areas we serve", "heading"), away("Ann Arbor", "list"), away("Detroit", "list"), away("Troy", "list")]
        ds = page(PROSE, extra=towns)
        self.assertTrue({"Ann Arbor", "Detroit", "Troy"} <= {ds[k].block.text for k in _remainder(ds)})

    def test_a_page_whose_run_holds_almost_everything_has_one_body(self):
        long = [d(PROSE[i % 4].replace("so", f"so in part {i}"), reasons=("prose",)) for i in range(40)]
        self.assertEqual(_remainder(page(PROSE, extra=())[:4] + long + page(PROSE)[4:]), [])

    def test_needs_three_headed_sections(self):
        ds = page(PROSE)[:2] + [away("Clear pricing", "heading"), away(PROSE[3])]
        self.assertEqual(_remainder(ds), [])


if __name__ == "__main__":
    unittest.main()
