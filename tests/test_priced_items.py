"""Shop grids whose linked item names sit above kept price lines."""

import unittest

from klaryon import filter_document
from klaryon.quality import _PRICE

INTRO = ("Indoor containers and the plants you put in them bring color, life and warmth to interiors in all "
         "seasons. We offer a broad range of pots designed for indoor use, from traditional to modern styles.")
ITEMS = [
    ("Gray Cathedral Pot and Saucer, 6½\" wide", "$38.00"),
    ("On Sale: French Harvest Pot and Saucer, Small", "$49.00 $24.50"),
    ("Scalloped Terracotta Pot and Saucer", "From $29.00"),
    ("Persephone Ceramic Planter", "$29.00"),
    ("Togo Pots Trio", "$7.95 - $19.00"),
]


def page(items):
    grid = "".join(f"<p><a href='/p/{n}'>{name}</a> SKU: S5{n}</p><p>{price}</p>" for n, (name, price) in enumerate(items))
    return ("<html><body><nav><a href='/'>Home</a></nav><main><h1>Indoor pots</h1>"
            f"<p>{INTRO}</p>{grid}</main><footer><a href='/terms'>Terms</a></footer></body></html>")


def read(source):
    return filter_document(source, input_format="html", article_body=True).text


class PricedItemTest(unittest.TestCase):
    def test_names_above_kept_prices_are_kept(self):
        text = read(page(ITEMS))
        for name, price in ITEMS:
            self.assertIn(name, text)
            self.assertIn(price, text)

    def test_three_priced_names_are_not_enough(self):
        self.assertNotIn(ITEMS[0][0], read(page(ITEMS[:3])))

    def test_price_lines(self):
        for line in ("$38.00", "$49.00 $24.50", "From $29.00", "$7.95 - $179.95", "1.299 TL", "€15"):
            self.assertIsNotNone(_PRICE.fullmatch(line), line)
        for line in ("Price drop", "38 pots", "Save $5 today"):
            self.assertIsNone(_PRICE.fullmatch(line), line)


if __name__ == "__main__":
    unittest.main()
