"""The cookie line printed by many developer sites is not page text."""

import unittest

from klaryon.quality import _UI


class ServiceCookieNoticeTest(unittest.TestCase):
    def test_notice_is_recognised(self):
        for text in ("docs.example.dev uses cookies from Google to deliver and enhance the quality of its services "
                     "and to analyze traffic.",
                     "Example uses cookies to provide the quality of our services."):
            self.assertTrue(_UI.match(text), text)

    def test_prose_about_cookies_is_not(self):
        for text in ("Facebook uses cookies to track users across the web.",
                     "The bakery uses cookies from local farms to deliver flavour to every customer."):
            self.assertFalse(_UI.match(text), text)
