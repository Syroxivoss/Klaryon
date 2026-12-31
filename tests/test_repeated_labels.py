"""Field labels that repeat across cards, each beside its kept value."""

import unittest

from klaryon import filter_document

BOTTLES = [("Narrow-Mouth Water Bottle 32 fl. oz.", "Screw Cap", "Narrow"),
           ("Vacuum Bottle with Chug Cap 36 fl. oz.", "Chug Cap", "Wide"),
           ("Graphic Wide-Mouth Water Bottle 32 fl. oz.", "Loop Cap", "Wide"),
           ("Insulated Trail Bottle 24 fl. oz.", "Flip Straw", "Medium")]


def card(n, name, cap, opening):
    return (f"<li><a href='/p/{n}'>{name}</a></li><li>${10 + n}.95</li>"
            f"<li>Cap Type:</li><li>{cap}</li><li>Bottle Opening:</li><li>{opening}</li>")


def page(bottles):
    return ("<html><body><nav><a href='/'>Home</a></nav><main><h1>Water bottles</h1><p>171 products</p>"
            "<ul>" + "".join(card(n, *b) for n, b in enumerate(bottles)) + "</ul></main>"
            "<footer><a href='/terms'>Terms</a></footer></body></html>")


def labels(text):
    return text.count("Cap Type:")


class RepeatedLabelTest(unittest.TestCase):
    def test_labels_beside_kept_values_are_kept(self):
        text = filter_document(page(BOTTLES), input_format="html", article_body=True).text
        self.assertEqual(labels(text), len(BOTTLES))


    def test_repeated_values_come_back_with_their_labels(self):
        same = [(name, "Screw Cap", opening) for name, _, opening in BOTTLES]
        text = filter_document(page(same), input_format="html", article_body=True).text
        self.assertEqual(text.count("Screw Cap"), len(same))
        self.assertEqual(labels(text), len(same))


if __name__ == "__main__":
    unittest.main()
