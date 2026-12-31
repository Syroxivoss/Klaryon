"""Forum footers: posting permissions and the board clock."""

import unittest

from klaryon import filter_document
from klaryon.quality import _UI

POSTS = [
    "My new card shows the wrong refresh rate after the last driver update, and the screen flickers in games.",
    "Try a clean install of the older driver first, then set the refresh rate again in the display settings.",
    "That worked for me as well, thanks, the panel now runs at the right rate and the flicker is gone.",
]
FOOTER = ["You may not post new threads", "You may not post replies", "You may not edit your posts",
          "All times are GMT +1. The time now is 14:01."]
PROSE = ["You may not post new threads in this forum until a moderator approves your first message.",
         "All times are GMT. The time now is 14:01 and the meeting starts soon."]


def page(footer):
    rows = "".join(f"<tr><td>{p}</td></tr>" for p in POSTS)
    rules = "".join(f"<tr><td>{line}</td></tr>" for line in footer)
    return (f"<html><body><table>{rows}</table><table>{rules}</table>"
            "<footer><a href='/terms'>Terms</a></footer></body></html>")


class ForumFooterTest(unittest.TestCase):
    def test_footer_lines_are_interface_text(self):
        text = filter_document(page(FOOTER), input_format="html", article_body=True).text
        for line in FOOTER:
            self.assertNotIn(line, text)
        for post in POSTS:
            self.assertIn(post, text)

    def test_sentences_stay(self):
        for line in PROSE:
            self.assertFalse(_UI.match(line), line)


if __name__ == "__main__":
    unittest.main()
