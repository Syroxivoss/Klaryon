"""Pages whose whole content sits in a noscript fallback, as forum software renders it."""

import unittest

from klaryon import filter_document
from klaryon.disclosure import reveal_noscript_page

POSTS_EN = [
    "After the last update every agent on my servers crashes a few minutes after it starts.",
    "I checked the logs and the crash always follows a failed connection to the parent node.",
    "Try removing the cached configuration and restarting the agent, which fixed it for me.",
    "That worked, thank you, the agents have been running without a crash since yesterday.",
]
POSTS_TR = [
    "Son güncellemeden sonra sunuculardaki her ajan başladıktan birkaç dakika sonra çöküyor.",
    "Kayıtlara baktım ve çökme her seferinde ana düğüme başarısız bir bağlantının ardından geliyor.",
    "Önbellekteki yapılandırmayı silip ajanı yeniden başlatmayı deneyin, bende sorunu çözdü.",
    "İşe yaradı, teşekkürler, ajanlar dünden beri hiç çökmeden çalışıyor.",
]


def thread(posts, shell="", notice=""):
    body = "".join(f"<div class='topic-body crawler-post'><div class='post'><p>{p}</p></div></div>" for p in posts)
    return ("<html><head><title>Agents crashing - Help - Community Forum</title></head><body>"
            f"<noscript>{notice or '<img src=/pixel.gif>'}</noscript>"
            f"<section id='main'>{shell}</section>"
            f"<noscript data-path='/t/agents-crashing/7798'><header><a href='/'>Community Forum</a></header>"
            f"<div id='main-outlet' class='wrap' role='main'><h1>Agents crashing</h1>{body}</div>"
            "<footer><a href='/privacy'>Privacy</a></footer></noscript>"
            "<script>window.app = 1;</script></body></html>")


def read(source):
    return filter_document(source, input_format="html", article_body=True).text


class NoscriptPageTest(unittest.TestCase):
    def test_forum_thread_in_noscript_is_read(self):
        for posts in (POSTS_EN, POSTS_TR):
            text = read(thread(posts))
            for post in posts:
                self.assertIn(post, text)

    def test_only_the_largest_noscript_becomes_a_container(self):
        source = thread(POSTS_EN)
        shown = reveal_noscript_page(source)
        self.assertEqual(shown.count("<noscript"), 1)
        self.assertIn("<div data-path='/t/agents-crashing/7798'>", shown)

    def test_notices_and_pages_with_their_own_text_are_unchanged(self):
        notice = ("<p>Please enable JavaScript to use this site. It does not work without it. "
                  "Reload the page after you turn it on.</p>")
        page = ("<html><body><noscript>" + notice + "</noscript><main><h1>Story</h1>"
                + "".join(f"<p>{p}</p>" for p in POSTS_EN) + "</main></body></html>")
        self.assertEqual(reveal_noscript_page(page), page)
        self.assertNotIn("Please enable JavaScript", read(page))
        visible = thread(POSTS_EN[:2], shell="".join(f"<p>{p}</p>" for p in POSTS_EN))
        self.assertEqual(reveal_noscript_page(visible), visible)
        short = thread(["One line.", "Two lines."])
        self.assertEqual(reveal_noscript_page(short), short)


if __name__ == "__main__":
    unittest.main()
