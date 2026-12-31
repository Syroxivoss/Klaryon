"""Turkish subscription and cookie lines, and Turkish prose density."""

import unittest

from klaryon import filter_document
from klaryon.quality import _SUBSCRIBE, _UI

STORY = [
    "İstanbul'da bu hafta düzenlenen bilim festivali, binlerce öğrenciyi ve araştırmacıyı bir araya getirdi.",
    "Festivalde gençler kendi projelerini sergiledi ve deneyimli bilim insanlarından geri bildirim aldı.",
    "Düzenleyiciler, gelecek yıl etkinliğin üç farklı şehirde daha yapılmasını planladıklarını açıkladı.",
]
INTERFACE = [
    "Abone ol ve yeni yazılardan ilk sen haberdar ol!",
    "Bu site deneyiminizi geliştirmek için çerez kullanmaktadır.",
    "Web sitemiz, size daha iyi hizmet sunmak amacıyla çerezler kullanır.",
    "Bültenimize abone olun, en yeni haberler e-posta kutunuza gelsin.",
    "E-posta listemize katılın ve hiçbir gelişmeyi kaçırmayın.",
    "Join our mailing list and never miss an update.",
    "Leave your email, and we will let you know when a dealer opens near you.",
    "E-posta adresinizi bırakın, mağazamız açıldığında size haber verelim.",
    "Acme uses cookies to ensure that we give you the best experience on our website.",
    "Save this event: Tech Writing Share this event: Tech Writing",
    "Your version of Internet Explorer is not longer supported. Please upgrade your browser.",
    "View Company Profile",
    "Cookies are small data files that allow a website to remember your visit.",
    "This website is owned and operated by Acme Media Holdings.",
    "Acme Dive news delivered to your inbox",
    "Get the free daily newsletter read by industry experts",
]
PROSE = [
    "Çerez politikası değiştiğinde tarayıcıların sakladığı bilgiler de bu değişiklikten etkilenebilir.",
    "Cookie policy changes can also affect the information that browsers store.",
    "Bu sitenin tarihi, çerez fabrikasının kullanılmaya başlandığı yıllara uzanır.",
    "Google uses cookies to follow people across many of the sites they visit.",
    "Save this event for later, because tickets sell out fast every year.",
    "View the company profile before you apply, since it lists the benefits and the time zones.",
    "This site is where the old mill stood before the river changed its course.",
    "Fresh bread delivered to your door every morning by the bakery down the street.",
]


def read(line):
    body = "".join(f"<p>{p}</p>" for p in STORY[:2]) + f"<p>{line}</p><p>{STORY[2]}</p>"
    return filter_document(f"<html><body><article><h1>Bilim festivali</h1>{body}</article></body></html>",
                           input_format="html", article_body=True)


class TurkishInterfaceTest(unittest.TestCase):
    def test_subscription_and_cookie_lines_are_interface_text(self):
        for line in INTERFACE:
            with self.subTest(line=line):
                self.assertTrue(_UI.match(line) or _SUBSCRIBE.match(line))
                result = read(line)
                self.assertNotIn(line, result.text)
                for paragraph in STORY:
                    self.assertIn(paragraph, result.text)

    def test_sentences_about_cookies_stay_prose(self):
        for line in PROSE:
            with self.subTest(line=line):
                self.assertFalse(_UI.match(line))
                self.assertIn(line, read(line).text)
        for label in ("Çerez politikası", "Cookie policy", "Çerez ayarları: değiştir"):
            self.assertTrue(_UI.match(label))

    def test_short_turkish_sentence_is_dense_but_a_byline_is_not(self):
        sentence = STORY[2]
        self.assertLess(len(sentence.split()), 12)
        self.assertLess(len(sentence), 120)
        result = read("Abone ol ve yeni yazılardan ilk sen haberdar ol!")
        kept = [d for d in result.decisions if d.block.text == sentence]
        self.assertEqual(kept[0].action, "keep")
        byline = "by Daniel Burstein, Senior Director, Content and Marketing, Research Institute"
        decisions = filter_document(f"<html><body><article><h1>Title</h1><p>{byline}</p>"
                                    + "".join(f"<p>{p}</p>" for p in STORY) + "</article></body></html>",
                                    input_format="html", article_body=True).decisions
        self.assertNotIn("prose", [r for d in decisions if d.block.text == byline for r in d.reasons])


if __name__ == "__main__":
    unittest.main()
