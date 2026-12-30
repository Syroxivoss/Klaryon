"""Forum threads whose posts each sit under a numbered permalink."""

import unittest

from klaryon import filter_document

POSTS_EN = [
    ["I just got a fifty gallon tank and I am planning which fish to keep in it this spring.",
     "I want a peaceful community with a few hiding places made from rock and pipe."],
    ["A snowflake eel would likely grow too large for that tank within a couple of years."],
    ["That size is a little small for some angels, but a pair of clownfish would be happy there."],
    ["Thanks for your answers, I will start with the clownfish and add more fish slowly."],
]
POSTS_TR = [
    ["Elli galonluk bir akvaryum aldım ve bu bahar içinde hangi balıkları besleyeceğimi planlıyorum.",
     "Kaya ve borulardan yapılmış birkaç saklanma yeri olan sakin bir topluluk istiyorum."],
    ["Kar tanesi yılan balığı birkaç yıl içinde o akvaryum için fazla büyüyebilir."],
    ["Bu boyut bazı türler için biraz küçük, ama bir çift palyaço balığı orada mutlu olur."],
    ["Cevaplarınız için teşekkürler, palyaço balıklarıyla başlayıp yavaş yavaş balık ekleyeceğim."],
]


def thread(posts, numbered=True):
    html = []
    for n, paragraphs in enumerate(posts, 1):
        marker = f"#{n}" if numbered else "Share"
        html.append(f"<article class='message'><header><h4><a href='/m/{n}'>member{n}</a></h4><h5>Member</h5>"
                    f"<ul><li><a href='/p/{n}'>Mar 6, 2024</a></li><li><a href='/p/{n}'>{marker}</a></li></ul></header>"
                    f"<article class='message-body'>" + "".join(f"<p>{p}</p>" for p in paragraphs)
                    + f"</article><footer><a href='/r/{n}'>Reactions:</a> someone</footer></article>")
    return ("<html><body><nav><a href='/'>Forums</a></nav><h1>New tank thoughts</h1>"
            + "".join(html) + "<footer><a href='/terms'>Terms</a></footer></body></html>")


def read(source):
    return filter_document(source, input_format="html", article_body=True).text


class ThreadPostTest(unittest.TestCase):
    def test_every_numbered_post_is_read(self):
        for posts in (POSTS_EN, POSTS_TR):
            text = read(thread(posts))
            for paragraphs in posts:
                for paragraph in paragraphs:
                    self.assertIn(paragraph, text)
            self.assertNotIn("Reactions", text)

    def test_without_numbered_markers_nothing_is_added(self):
        text = read(thread(POSTS_EN, numbered=False))
        self.assertNotIn(POSTS_EN[3][0], text)

    def test_two_markers_are_not_a_thread(self):
        text = read(thread(POSTS_EN[:2]))
        self.assertIn(POSTS_EN[0][0], text)
        self.assertNotIn(POSTS_EN[1][0], text)


if __name__ == "__main__":
    unittest.main()
