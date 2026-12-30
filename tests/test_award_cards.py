"""Award and project cards: a label, a linked title and the maker's name."""

import unittest

from klaryon import filter_document

INTRO = ("The twentieth annual awards recognised standout projects across the design industry, with winners "
         "revealed by the editor during a ceremony in Manhattan in December.")
CARDS = [
    ("Winner", "Boa Viagem Apartment", "Architects Office"),
    ("Honoree", "Sete Apartment", "Studio Arthur Casas"),
    ("Honoree", "Central Park Apartment", "SheltonMindel"),
    ("Honoree", "Digital Aesthetics Apartment", "UR Bureau"),
]


def page(cards):
    items = "".join(f"<li><p class='type'>{label}</p><a href='/a/{n}'><h4>{title}</h4></a><p>{maker}</p></li>"
                    for n, (label, title, maker) in enumerate(cards))
    return ("<html><body><nav><a href='/'>Home</a></nav><article><h1>Best of Year winners</h1>"
            f"<p>{INTRO}</p><h3>Apartment</h3><ul>{items}</ul></article>"
            "<footer><a href='/terms'>Terms</a></footer></body></html>")


class AwardCardTest(unittest.TestCase):
    def test_card_titles_are_kept_with_their_makers(self):
        text = filter_document(page(CARDS), input_format="html", article_body=True).text
        for label, title, maker in CARDS:
            self.assertIn(title, text)
            self.assertIn(maker, text)

    def test_two_cards_are_not_enough(self):
        text = filter_document(page(CARDS[:2]), input_format="html", article_body=True).text
        self.assertNotIn(CARDS[0][1], text)


if __name__ == "__main__":
    unittest.main()
