"""Shop banners that print one copy of a notice for every market."""

import unittest

from klaryon import filter_document

MARKETS = ["$60 CAD", "$110 AUD", "65€", "R$670", "¥990", "480kr", "₹11,230", "MX$1,320"]
STEPS_EN = [
    ("Select your cleanser", "A proper cleanse makes sure the skin is clean and ready for the next steps of the routine."),
    ("Select your treatments", "Serums and treatments are made to help with the skin concerns you care about most."),
    ("Select your moisturizer", "Every skin type needs water, so choose a moisturizer that matches how your skin feels."),
]
STEPS_TR = [
    ("Temizleyicinizi seçin", "İyi bir temizlik cildin temiz kalmasını ve rutinin sonraki adımlarına hazır olmasını sağlar."),
    ("Bakım ürünlerinizi seçin", "Serumlar ve bakım ürünleri en çok önem verdiğiniz cilt sorunlarına yardım etmek için yapılır."),
    ("Nemlendiricinizi seçin", "Her cilt tipi suya ihtiyaç duyar, bu yüzden cildinize uyan bir nemlendirici seçin lütfen."),
]


def page(steps, tail="For more information on shipping rates and timelines, please visit our international page"):
    slides = "".join(f"<span><p>Free standard shipping on orders {m} or more. {tail}</p></span>" for m in MARKETS)
    blocks = "".join(f"<h3>{title}</h3><p>{text}</p><p>Select one or more</p>" for title, text in steps)
    return ("<html><body><div class='promo-bar'><div class='carousel'>" + slides + "</div></div>"
            "<nav><a href='/'>Home</a> <a href='/skincare'>Skincare</a> <a href='/body'>Body</a></nav>"
            "<main><h1>Custom skincare set</h1><p>Create your own routine with three to five products and save ten percent "
            f"on the whole set.</p>{blocks}</main><footer><a href='/help'>Help</a></footer></body></html>")


def read(source):
    return filter_document(source, input_format="html", article_body=True).text


class BannerVariantTest(unittest.TestCase):
    def test_market_copies_give_way_to_the_page(self):
        for steps in (STEPS_EN, STEPS_TR):
            text = read(page(steps))
            self.assertNotIn("Free standard shipping", text)
            for _title, step in steps:
                self.assertIn(step, text)

    def test_paragraphs_with_different_endings_are_not_variants(self):
        story = "".join(
            f"<p>On day {d} of the trip we walked along the river and stopped at a small village {w}.</p>"
            for d, w in enumerate(["for bread", "to rest our feet", "near an old mill", "with a quiet square",
                                   "beside the bridge", "under tall trees"], 1))
        text = read(f"<html><body><article><h1>River walk</h1>{story}</article></body></html>")
        self.assertIn("near an old mill", text)
        self.assertIn("under tall trees", text)

    def test_templated_sections_under_headings_are_not_variants(self):
        sections = "".join(
            f"<h2>Field station {i}</h2><p>The observers at point {i} counted the saplings on the bank "
            "and recorded the amount of rainfall in the neighbourhood after the autumn storms.</p>"
            for i in range(6))
        text = read(f"<html><body><h1>Mapping the river</h1>{sections}</body></html>")
        self.assertIn("The observers at point 5 counted", text)
