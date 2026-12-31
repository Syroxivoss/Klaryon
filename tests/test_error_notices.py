"""Page error notices are interface text, not content."""

import unittest

from klaryon.quality import _UI


class ErrorNoticeTest(unittest.TestCase):
    def test_captcha_and_retry_notices_are_interface_text(self):
        for text in ("Captcha failed to load. Try using a different browser or disabling ad blockers.",
                     "There was a problem calculating your shipping. Please try again."):
            self.assertTrue(_UI.match(text), text)

    def test_a_sentence_about_a_problem_is_not(self):
        self.assertFalse(_UI.match("There was a problem with the old bridge, and engineers spent years on it."))
        # A form's own error message is left to the form notice rules.
        self.assertFalse(_UI.match("There was a problem with the form. Please try again."))


if __name__ == "__main__":
    unittest.main()
