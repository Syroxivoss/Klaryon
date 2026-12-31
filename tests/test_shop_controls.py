"""Star ratings read out for screen readers and runs of skip links are interface text."""

import unittest

from klaryon.quality import _UI


class ShopControlTest(unittest.TestCase):
    def test_ratings_and_skip_links_are_interface(self):
        for text in ("4Rated 4 stars out of 5(91)", "Rated 4.5 stars out of 5", "3Rated 3 stars out of 5(4)",
                     "Skip to search resultsSkip to filtersSkip to sortSkip to selected filters"):
            with self.subTest(text=text):
                self.assertTrue(_UI.match(text))

    def test_a_sentence_about_a_rating_is_not(self):
        for text in ("Rated 4 stars out of 5 by critics for its bold story and sharp writing.",
                     "Skip to the end of the chapter if you already know the basics."):
            with self.subTest(text=text):
                self.assertFalse(_UI.match(text))


if __name__ == "__main__":
    unittest.main()
