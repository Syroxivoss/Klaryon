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


    def test_post_headers_go(self):
        headers = [f"member{n} October {n + 9}, 2025, 2:1{n}pm {n + 1}" for n in range(3)]
        body = "".join(f"<div class='post'><p>{h}</p><p>{p}</p></div>" for h, p in zip(headers, POSTS))
        source = f"<html><body><main><h1>Agents crashing</h1>{body}</main></body></html>"
        text = filter_document(source, input_format="html", article_body=True).text
        for header in headers:
            self.assertNotIn(header, text)
        for post in POSTS:
            self.assertIn(post, text)

    def test_member_panels_are_interface_text(self):
        for line in ("Join Date: Mar 2016", "Registered User", "Posting Rules", "[IMG] code is On",
                     "HTML code is Off", "30th March 2025, 16:26 #1 | Link"):
            self.assertTrue(_UI.match(line), line)


    def test_a_long_ownership_notice_goes(self):
        notice = ("This website is owned and operated by Acme Media Holdings, part of a global network that "
                  "informs, educates and connects professionals across many industries and markets every day, "
                  "and whose registered office is in London, where all copyright in the pages resides and "
                  "where the company is registered under its own number.")
        self.assertGreater(len(notice), 300)
        body = "".join(f"<p>{p}</p>" for p in POSTS) + f"<p>{notice}</p>"
        text = filter_document(f"<html><body><main>{body}</main></body></html>", input_format="html",
                               article_body=True).text
        self.assertNotIn("owned and operated", text)
        self.assertIn(POSTS[0], text)


    def test_the_board_notice_is_interface_text(self):
        for line in ("Welcome to Doom9's Forum, THE in-place to be for everyone interested in DVD conversion.",
                     "Before you start posting please read the forum rules. By posting to this forum you agree "
                     "to abide by the rules."):
            self.assertTrue(_UI.match(line), line)
        self.assertFalse(_UI.match("Welcome to the forum, we tried this last year and the old firmware handled "
                                   "the refresh rate correctly on every card we tested, including the older ones."))

    def test_post_counts_go_after_the_posts_are_read(self):
        body = "".join(f"<div class='post'><p>Posts: {n + 1},077</p><p>{p}</p></div>" for n, p in enumerate(POSTS))
        source = f"<html><body><main><h1>Refresh rate</h1>{body}</main></body></html>"
        text = filter_document(source, input_format="html", article_body=True).text
        self.assertNotIn("Posts:", text)
        for post in POSTS:
            self.assertIn(post, text)


if __name__ == "__main__":
    unittest.main()
