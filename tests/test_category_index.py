"""The category tiles of a page that keeps nothing else."""

import unittest

from klaryon import filter_document

TILES = ["Home Appliance (1)", "Radios (4)", "Power Banks (158)", "Bluetooth Speakers (44)"]


def page(tiles=TILES, prose=""):
    grid = "".join(f"<h2><a href='/c/{n}'>{t}</a></h2>" for n, t in enumerate(tiles))
    return (f"<html><body><nav><a href='/'>Home</a><a href='/shop'>Shop</a></nav>"
            f"<main>{grid}{prose}</main><footer><a href='/terms'>Terms</a></footer></body></html>")


def read(source):
    return filter_document(source, input_format="html", article_body=True).text


class CategoryIndexTest(unittest.TestCase):
    def test_tiles_of_an_otherwise_empty_page_are_kept(self):
        text = read(page())
        for tile in TILES:
            self.assertIn(tile, text)

    def test_two_tiles_are_not_an_index(self):
        self.assertNotIn("Radios (4)", read(page(TILES[:2])))

    def test_a_page_with_its_own_text_keeps_its_tiles_out(self):
        prose = ("<p>Our electronics range covers everything from small chargers to home appliances, and every "
                 "product ships with a two year warranty and free returns within thirty days of delivery.</p>")
        self.assertNotIn("Radios (4)", read(page(prose=prose)))


    def test_named_tiles_below_an_introduction_are_kept(self):
        models = ["16", "16 Plus", "16 Pro", "15", "15 Plus", "15 Pro"]
        prose = ("<p>Our replacement parts are tested before they ship and come with a guarantee, so you can "
                 "repair your own phone at home with the right tools and a clear guide for every step.</p>")
        grid = "".join(f"<h3><a href='/p/{n}'>iPhone {m} Parts</a></h3>" for n, m in enumerate(models))
        text = read(f"<html><body><main><h1>iPhone Parts</h1>{prose}<article>{grid}</article></main></body></html>")
        self.assertIn("iPhone 15 Pro Parts", text)

    def test_headlines_do_not_share_a_naming_pattern(self):
        prose = ("<p>Our replacement parts are tested before they ship and come with a guarantee, so you can "
                 "repair your own phone at home with the right tools and a clear guide for every step.</p>")
        titles = ["Council approves budget", "Storm closes schools", "Team wins final", "Prices rise again",
                  "Bridge reopens today", "Library extends hours"]
        grid = "".join(f"<h3><a href='/s/{n}'>{t}</a></h3>" for n, t in enumerate(titles))
        text = read(f"<html><body><main><h1>News</h1>{prose}<article>{grid}</article></main></body></html>")
        self.assertNotIn("Storm closes schools", text)


if __name__ == "__main__":
    unittest.main()
