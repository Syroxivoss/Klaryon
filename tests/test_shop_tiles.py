"""Product tiles whose linked name sits in a list beside kept property lines."""

import unittest

from klaryon import filter_document
from klaryon.quality import _UI

TILES = [
    ("Nalgene Sustain Narrow-Mouth Water Bottle - 32 fl. oz.", "$10.93", "Screw Cap"),
    ("YETI Rambler Vacuum Bottle with Chug Cap - 36 fl. oz.", "$50.00", "Chug Cap"),
    ("Hydro Flask Wide-Mouth Bottle with Flex Straw Cap - 24 fl. oz.", "$44.95", "Straw Cap"),
    ("Grayl GeoPress Water Filter and Purifier Bottle - 24 fl. oz.", "$99.95", "Press Cap"),
]


def page():
    tiles = "".join(f"<li><ul><li><a href='/p/{n}'>{name}</a></li><li>{price}</li>"
                    f"<li>{n + 3}0 reviews with an average rating of 4.{n} out of 5 stars</li>"
                    f"<li>Cap Type:</li><li>{cap}</li><li>Add {name} to Compare</li></ul></li>"
                    for n, (name, price, cap) in enumerate(TILES))
    return ("<html><body><nav><a href='/'>Home</a></nav><main><h1>Water bottles</h1>"
            f"<ul>{tiles}</ul></main><footer><a href='/terms'>Terms</a></footer></body></html>")


class ShopTileTest(unittest.TestCase):
    def test_names_are_kept_and_shop_controls_removed(self):
        text = filter_document(page(), input_format="html", article_body=True).text
        for name, price, cap in TILES:
            self.assertIn(name, text)
            self.assertIn(price, text)
        self.assertNotIn("to Compare", text)
        self.assertNotIn("average rating", text)

    def test_ordinary_sentences_are_not_shop_controls(self):
        for line in ("Add the flour to compare textures before baking it.",
                     "Reviews with an average rating below three are hidden by default."):
            self.assertIsNone(_UI.match(line))


if __name__ == "__main__":
    unittest.main()
