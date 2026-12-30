"""Forum threads whose posts are sibling articles closing with one control."""

import unittest

from klaryon import filter_document

OPENING = [
    "A thread to thank the moderators and members who kept this forum running for so many years.",
    "I have been getting gateway errors almost every day since the last update to the site.",
    "So in case the forum does shut down, I wanted to say how much this place has meant to me.",
    "Thank you all for making this a great place to share what we built and what we learned.",
]
REPLIES = [
    "This has been an amazing place to learn about rockets, thanks everyone.",
    "Quite a short journey for me, but a good one nonetheless and I will miss it.",
    "I found my first real friends online here, and I still talk to many of them.",
    "Whatever happens next, the guides people wrote here taught me how to fly.",
]


def post(n, paragraphs, control):
    return (f"<article class='post'><aside><h3><a href='/u/{n}'>member{n}</a></h3><p>Members</p>"
            f"<ul><li><a href='/u/{n}/posts'>{n}00 posts</a></li><li>About me:</li></ul></aside>"
            f"<div class='body'><p>June {n + 18}, 2024</p>" + "".join(f"<p>{p}</p>" for p in paragraphs)
            + f"</div><ul><li><a href='/quote/{n}'>{control}</a></li></ul></article>")


def thread(controls):
    posts = [post(0, OPENING, controls[0])] + [post(n, [r], c) for n, (r, c) in enumerate(zip(REPLIES, controls[1:]), 1)]
    return ("<html><body><nav><a href='/'>Forums</a></nav><main><h1>If the forum comes to an end</h1>"
            + "".join(posts) + "</main><footer><a href='/terms'>Terms</a></footer></body></html>")


def read(source):
    return filter_document(source, input_format="html", article_body=True).text


class SiblingPostTest(unittest.TestCase):
    def test_replies_beside_the_kept_post_are_kept(self):
        text = read(thread(["Quote"] * 5))
        for paragraph in OPENING + REPLIES:
            self.assertIn(paragraph, text)
        self.assertNotIn("About me", text)

    def test_articles_that_close_differently_are_not_posts(self):
        text = read(thread(["Quote", "Read more", "Share", "Save", "Print"]))
        for paragraph in OPENING:
            self.assertIn(paragraph, text)
        self.assertNotIn(REPLIES[1], text)


if __name__ == "__main__":
    unittest.main()
