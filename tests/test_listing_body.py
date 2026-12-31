"""Catalogue and job board pages whose content is a list of linked items."""

import unittest

from klaryon import filter_document

ITEMS_EN = [
    ("BenQ short throw laser projector 5100 lumens", "Manufacturer: BenQ", "Price: $4,899.00"),
    ("Samsung ultra short throw laser projector", "Manufacturer: Samsung", "Price: $6,496.00"),
    ("Hisense smart projector with built-in speakers", "Manufacturer: Hisense", "Price: $2,999.00"),
    ("Epson home cinema projector with lens shift", "Manufacturer: Epson", "Price: $3,499.00"),
    ("Sony native projector for dedicated theaters", "Manufacturer: Sony", "Price: $7,999.00"),
]
ITEMS_TR = [
    ("BenQ kısa mesafe lazer projeksiyon cihazı 5100 lümen", "Üretici: BenQ", "Fiyat: 4.899 TL"),
    ("Samsung ultra kısa mesafe lazer projeksiyon cihazı", "Üretici: Samsung", "Fiyat: 6.496 TL"),
    ("Hisense dahili hoparlörlü akıllı projeksiyon cihazı", "Üretici: Hisense", "Fiyat: 2.999 TL"),
    ("Epson lens kaydırmalı ev sineması projeksiyon cihazı", "Üretici: Epson", "Fiyat: 3.499 TL"),
    ("Sony özel sinema odaları için projeksiyon cihazı", "Üretici: Sony", "Fiyat: 7.999 TL"),
]
# A catalogue page shows more than a handful of items.
ITEMS_EN += [(f"{title} (2025 edition)", maker, price.replace("9.00", "5.00")) for title, maker, price in ITEMS_EN]
ITEMS_TR += [(f"{title} (2025 modeli)", maker, price.replace("9 TL", "5 TL")) for title, maker, price in ITEMS_TR]
STORY = [
    "The city council voted on Tuesday to extend the bus network to three new neighbourhoods next spring.",
    "Officials said the new routes would serve about twelve thousand residents who now drive to work.",
    "The plan also adds evening buses on weekends, which riders had asked for in a survey last year.",
    "Work on the new stops will start in January and should finish before the routes open in April.",
]


def catalogue(items, before=""):
    grid = "".join(f"<div class='item'><a href='/p/{n}'>{t}</a><h4><a href='/p/{n}'>{m}</a></h4>"
                   f"<h4><a href='/p/{n}'>{p}</a></h4></div>" for n, (t, m, p) in enumerate(items))
    menu = "".join(f"<li><a href='/c/{n}'>Category {n}</a></li>" for n in range(12))
    return ("<html><body><nav><ul>" + menu + "</ul></nav>"
            "<select aria-label='Sort by'><option>Price: low to high</option><option>Newest first</option></select>"
            f"{before}<div class='grid'>{grid}</div>"
            "<footer><a href='/about'>About us</a> <a href='/privacy'>Privacy</a></footer></body></html>")


def read(source):
    return filter_document(source, input_format="html", article_body=True).text


class ListingBodyTest(unittest.TestCase):
    def test_catalogue_without_prose_keeps_its_items(self):
        for items in (ITEMS_EN, ITEMS_TR):
            text = read(catalogue(items))
            for title, maker, price in items:
                self.assertIn(title, text)
                self.assertIn(price, text)
            self.assertNotIn("Category 3", text)
            self.assertNotIn("Privacy", text)

    def test_card_buttons_stay_out_of_the_catalogue(self):
        for items, button in ((ITEMS_EN, "Add to cart"), (ITEMS_TR, "Sepete ekle")):
            grid = "".join(f"<div class='item'><a href='/p/{n}'>{t}</a><h4><a href='/p/{n}'>{m}</a></h4>"
                           f"<h4><a href='/p/{n}'>{p}</a></h4><a href='/cart/{n}'>{button}</a></div>"
                           for n, (t, m, p) in enumerate(items))
            text = read(catalogue([]).replace("<div class='grid'></div>", f"<div class='grid'>{grid}</div>"))
            self.assertIn(items[0][0], text)
            self.assertNotIn(button, text)

    def test_a_short_category_index_is_kept(self):
        letters = {"A": "Adapters Adjusters Aligners Anchors", "B": "Bands Belt Keepers Binders Bolts Braces",
                   "C": "Caps Catches Chairs Clamps Clasps Clips", "E": "Ends Escutcheons Eyes",
                   "F": "Fasteners Fastening Devices Ferrules", "H": "Hangers Hardware Hasps Hooks",
                   "L": "Lacing Lanyards Latches Levelers Locks", "N": "Nails Nuts Brads",
                   "P": "Pins Plates Plugs Posts", "R": "Releases Retainers Rings Rivets",
                   "S": "Screws Shackles Sleeves Sockets Spikes", "W": "Washers Wedges Wing Nuts"}
        # About ninety words: fewer than a hundred, more than eighty.
        index = "".join(f"<h3>{k}</h3><p>" + " ".join(f"<a href='/c/{w}'>{w}{' Parts' if n % 3 else ''}</a>"
                                                       for n, w in enumerate(v.split())) + "</p>"
                        for k, v in letters.items())
        text = read(catalogue([], before="<h1>Fasteners and hardware categories</h1>" + index))
        self.assertIn("Screws", text)
        self.assertIn("Lanyards", text)

    def test_short_result_labels_are_not_prose_of_the_page(self):
        fields = ("Image", "SKU", "Rating", "Price", "Stock", "Availability", "Add to cart", "Description",
                  "Content", "Weight", "Dimensions", "Additional information", "Hide similarities",
                  "Highlight differences", "Main menu", "Brand name", "Colour options", "Warranty period",
                  "Delivery time", "Customer rating", "Model number", "Release year")
        labels = ("<main><p>Showing 1–16 of 29 results</p></main>"
                  "<ul>" + "".join(f"<li>{f}</li>" for f in fields) + "</ul>")
        text = read(catalogue(ITEMS_EN, before=labels))
        for title, maker, price in ITEMS_EN:
            self.assertIn(title, text)

    def test_a_short_popup_beside_a_long_catalogue_does_not_hide_it(self):
        popup = ("<main><p>We are growing our dealer network across the country this year.</p>"
                 "<p>Leave your email address and we will tell you when a dealer opens near you.</p>"
                 "<p>Use your location to find the closest service provider near your home.</p>"
                 "<p>Our team answers every message within two working days of receiving it.</p></main>")
        items = ITEMS_EN * 3
        text = read(catalogue(items, before=popup))
        for title, maker, price in ITEMS_EN:
            self.assertIn(title, text)

    def test_a_long_catalogue_beside_one_shop_paragraph(self):
        blurb = ("<main><p>Projectors turn any wall into a cinema screen, and our range covers every room size, "
                 "from compact models for a small flat to laser projectors for a dedicated home theatre with "
                 "a large screen, bright images and quiet fans that stay out of the way during a film, "
                 "and our advisers can help you compare brightness, throw distance and lamp life before you buy.</p>"
                 "<p>Every projector ships free and can be returned within thirty days if it does not suit you.</p></main>")
        items = [(f"{t} model {n}", m, p) for n in range(16) for t, m, p in ITEMS_EN]
        text = read(catalogue(items, before=blurb))
        self.assertIn(items[0][0], text)
        self.assertIn(items[-1][0], text)

    def test_an_article_beside_a_huge_link_list_keeps_only_the_article(self):
        extra = ["Drivers will be hired over the winter, and the council expects to train forty of them by March.",
                 "A public meeting about the timetable will be held at the town hall on the first Monday of February."]
        story = "<main><h1>Bus network grows</h1>" + "".join(f"<p>{p}</p>" for p in STORY + extra) + "</main>"
        items = [(f"{t} model {n}", m, p) for n in range(12) for t, m, p in ITEMS_EN]
        text = read(catalogue(items, before=story))
        for paragraph in STORY:
            self.assertIn(paragraph, text)
        self.assertNotIn(items[0][0], text)

    def test_a_page_with_its_own_prose_keeps_only_the_prose(self):
        story = "<main><h1>Bus network grows</h1>" + "".join(f"<p>{p}</p>" for p in STORY) + "</main>"
        text = read(catalogue(ITEMS_EN, before=story))
        for paragraph in STORY:
            self.assertIn(paragraph, text)
        self.assertNotIn(ITEMS_EN[0][0], text)

    def test_a_few_linked_lines_are_not_a_catalogue(self):
        self.assertNotIn(ITEMS_EN[0][0], read(catalogue(ITEMS_EN[:2])))


if __name__ == "__main__":
    unittest.main()
