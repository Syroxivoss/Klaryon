"""Forum post lists that software wraps in a moderation form."""

import unittest

from klaryon import filter_document
from klaryon.disclosure import unwrap_content_forms

POSTS_EN = [
    "Which hosting company do you use for a small survival server with about twenty players?",
    "We moved to a dedicated machine last year and the lag disappeared almost completely.",
    "Shared plans are cheaper, but the memory limits made our server crash every weekend.",
    "Check whether the host lets you install your own plugins before you pay for a year.",
    "Thanks, that is useful advice, I will ask their support team about plugins first.",
    "We tried three hosts and the one with the best support was not the most expensive.",
]
POSTS_TR = [
    "Yaklaşık yirmi oyunculu küçük bir hayatta kalma sunucusu için hangi firmayı kullanıyorsunuz?",
    "Geçen yıl özel bir makineye geçtik ve gecikme neredeyse tamamen ortadan kalktı.",
    "Paylaşımlı paketler daha ucuz, ama bellek sınırları sunucumuzu her hafta sonu çökertti.",
    "Bir yıllık ödeme yapmadan önce firmanın kendi eklentilerinizi kurmanıza izin verip vermediğine bakın.",
    "Teşekkürler, faydalı bir tavsiye, önce destek ekibine eklentileri soracağım.",
    "Üç firma denedik ve en iyi desteği veren en pahalısı değildi.",
]


def page(posts, fields="<input type='hidden' name='_xfToken' value='x'>"):
    items = "".join(f"<li class='message'><div class='messageContent'><article><blockquote>{p}</blockquote>"
                    f"</article></div></li>" for p in posts)
    return ("<html><body><nav><a href='/'>Home</a> <a href='/forums'>Forums</a></nav>"
            "<form action='login/login' method='post'><input type='text' name='login'>"
            "<input type='password' name='password'><input type='submit' value='Log in'></form>"
            "<h1>Best server hosts</h1>"
            f"<form action='inline-mod/post/switch' method='post' class='InlineModForm'><ol>{items}</ol>{fields}</form>"
            "<footer><a href='/help'>Help</a></footer></body></html>")


def read(source):
    return filter_document(source, input_format="html", article_body=True).text


class ContentFormTest(unittest.TestCase):
    def test_posts_inside_a_moderation_form_are_read(self):
        for posts in (POSTS_EN, POSTS_TR):
            text = read(page(posts))
            for post in posts:
                self.assertIn(post, text)

    def test_only_the_post_form_becomes_a_container(self):
        shown = unwrap_content_forms(page(POSTS_EN))
        self.assertEqual(shown.count("<form"), 1)
        self.assertIn("<form action='login/login'", shown)
        self.assertIn("<div action='inline-mod/post/switch'", shown)

    def test_forms_with_fields_or_little_prose_are_unchanged(self):
        for fields in ("<input type='text' name='q'>", "<input name='q'>", "<textarea>Reply</textarea>",
                       "<select><option>Sort</option></select>", "<input type='email' name='e'>"):
            source = page(POSTS_EN, fields=fields)
            self.assertEqual(unwrap_content_forms(source), source)
        short = page(POSTS_EN[:3])
        self.assertEqual(unwrap_content_forms(short), short)


if __name__ == "__main__":
    unittest.main()
