"""News listing cards: a long linked headline, a topic tag and a summary."""

import unittest

from klaryon import filter_document

CARDS = [
    ("Battlefield 6 Teases What Exactly It Has in Store for Fans With Its 2026 Updates", "Battlefield 6",
     "The studio gives players a hint at what can be expected from the game's updates next year."),
    ("Sony Is Acquiring a Beloved Franchise That First Started Seventy Five Years Ago for a Huge Sum", "Sony",
     "Sony confirms a major acquisition of a comic strip franchise that is loved around the world."),
    ("Marathon Art Director Leaves the Studio Just Three Months Before the Shooter's Official Launch", "Marathon",
     "The extraction shooter is right around the corner, but its art director has stepped away."),
    ("Steam's Annual Winter Sale Is Officially Live With Some of the Year's Best Deals on Games", "Steam",
     "The event offers deep discounts on many of the most popular games released this year."),
]


def page(tag=True):
    cards = "".join(f"<h3><a href='/n/{n}'>{title}</a></h3>" + (f"<p><a href='/t/{n}'>{topic}</a></p>" if tag else "")
                    + f"<p>{summary}</p><p><a href='/a/{n}'>By Staff</a></p>"
                    for n, (title, topic, summary) in enumerate(CARDS))
    return ("<html><body><nav><a href='/'>Home</a></nav><main><h1>Gaming News</h1>"
            f"{cards}</main><footer><a href='/terms'>Terms</a></footer></body></html>")


class NewsCardTest(unittest.TestCase):
    def test_long_headlines_are_kept_across_a_topic_tag(self):
        for tag in (True, False):
            with self.subTest(tag=tag):
                text = filter_document(page(tag), input_format="html", article_body=True).text
                for title, topic, summary in CARDS:
                    self.assertIn(title, text)
                    self.assertIn(summary, text)


if __name__ == "__main__":
    unittest.main()
