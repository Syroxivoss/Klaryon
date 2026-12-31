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


def thread(posts, numbered=True, order=None, label="{n}", linked=True):
    html = []
    for n, paragraphs in zip(order or range(1, len(posts) + 1), posts):
        marker = "#" + label.format(n=n) if numbered else "Share"
        marker = f"<a href='/p/{n}'>{marker}</a>" if linked else marker
        html.append(f"<article class='message'><header><h4><a href='/m/{n}'>member{n}</a></h4><h5>Member</h5>"
                    f"<ul><li><a href='/p/{n}'>Mar 6, 2024</a></li><li>{marker}</li></ul></header>"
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

    def test_dated_reordered_and_unlinked_markers(self):
        for options in ({"label": "{n} · Aug 7, 2023"}, {"order": [1, 2, 4, 3]}, {"linked": False}):
            with self.subTest(options=options):
                text = read(thread(POSTS_EN, **options))
                for paragraphs in POSTS_EN:
                    for paragraph in paragraphs:
                        self.assertIn(paragraph, text)

    def test_an_unlinked_numbered_title_is_not_a_post_marker(self):
        text = read(thread(POSTS_EN, label="{n} - Best clownfish tank", linked=False))
        self.assertNotIn(POSTS_EN[3][0], text)

    def test_post_by_lines_head_posts(self):
        replies = [["Me too."], ["Same here, thanks."], ["Seeing the same issue as well."]]
        thread = [POSTS_EN[0] * 3] + replies
        posts = "".join(
            f"<div class='post'><div class='inner'><dl class='postprofile'><dt><a href='/u/{n}'>member{n}</a></dt>"
            f"<dd><strong>Posts:</strong> <a href='/s/{n}'>5{n}</a></dd><dd><strong>Joined:</strong> 1. Mar 2023</dd></dl>"
            f"<div class='postbody'><h3><a href='#p{n}'>Re: New tank thoughts</a></h3>"
            f"<p class='author'><a href='#p{n}'><span>Post</span></a> by <strong><a href='/u/{n}'>member{n}</a></strong> » "
            f"<time>12. Sep 2024, 0{n}:38</time></p><div class='content'>" + "<br><br>".join(paragraphs)
            + "</div></div><div class='back2top'><a href='#top'>Top</a></div></div></div>"
            for n, paragraphs in enumerate(thread, 1))
        source = ("<html><body><nav><a href='/'>Forums</a></nav><main><h1>New tank thoughts</h1>"
                  + posts + "</main><footer><a href='/terms'>Terms</a></footer></body></html>")
        text = read(source)
        for [reply] in replies:
            self.assertIn(reply, text)

    def test_without_numbered_markers_nothing_is_added(self):
        text = read(thread(POSTS_EN, numbered=False))
        self.assertNotIn(POSTS_EN[3][0], text)

    def test_two_markers_are_not_a_thread(self):
        text = read(thread(POSTS_EN[:2]))
        self.assertIn(POSTS_EN[0][0], text)
        self.assertNotIn(POSTS_EN[1][0], text)


if __name__ == "__main__":
    unittest.main()
