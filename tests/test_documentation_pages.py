"""Documentation landing pages, hidden page shells and postponed streamed segments."""

import unittest

from klaryon import filter_document, quality
from klaryon.disclosure import reveal_page_shell
from klaryon.streaming import reveal_segments

CARDS_EN = [
    ("Build user interfaces", "The interface toolkit simplifies layout work with less code and live previews of every screen."),
    ("Write in a modern language", "Most of the top applications use this language because it is concise, safe and fully supported."),
    ("Use the shared libraries", "The suite of libraries implements common patterns so you can focus on the code that matters to you."),
    ("Test before you ship", "Testing guidance explains how to check every layer of an application before it reaches real users."),
]
CARDS_TR = [
    ("Arayüz oluşturun", "Arayüz araç takımı, daha az kodla ve her ekranın canlı önizlemesiyle düzen işini kolaylaştırır."),
    ("Modern bir dil kullanın", "Önde gelen uygulamaların çoğu bu dili kullanır çünkü kısa, güvenli ve tam olarak desteklenir."),
    ("Ortak kütüphaneleri kullanın", "Kütüphane paketi yaygın kalıpları uygular, böylece önemli olan koda odaklanabilirsiniz."),
    ("Yayından önce test edin", "Test rehberi, bir uygulamanın her katmanını gerçek kullanıcılara ulaşmadan önce nasıl denetleyeceğinizi anlatır."),
]
INTRO_EN = "Start here to learn the platform, from your first project to a published application used by many people."
INTRO_TR = "Platformu öğrenmeye buradan başlayın; ilk projenizden birçok kişinin kullandığı yayımlanmış bir uygulamaya kadar."


def _landing(intro, cards, action="Learn more"):
    body = "".join(
        f"<h3><a href='/guide/{i}'>{title}</a></h3><p>{text}</p><p><a href='/guide/{i}/start'>{action}</a></p>"
        for i, (title, text) in enumerate(cards))
    return ("<html><body><header><nav><a href='/'>Home</a> <a href='/docs'>Docs</a> <a href='/blog'>Blog</a></nav>"
            f"</header><main><h1>Get started</h1><p>{intro}</p>{body}</main>"
            "<footer><a href='/terms'>Terms</a> <a href='/privacy'>Privacy</a></footer></body></html>")


class DocumentationCardTest(unittest.TestCase):
    def test_card_descriptions_are_kept_in_both_languages(self):
        for intro, cards in ((INTRO_EN, CARDS_EN), (INTRO_TR, CARDS_TR)):
            text = filter_document(_landing(intro, cards), input_format="html", article_body=True).text
            for _, description in cards:
                self.assertIn(description, text)
            self.assertNotIn("Learn more", text)
            self.assertNotIn("Privacy", text)

    def test_teaser_grid_beside_a_longer_article_is_not_neutral(self):
        article = "".join(
            f"<p>The council met for the {n} time this year and debated the new transport budget in detail, "
            "with residents speaking on both sides of the proposal for several hours.</p>" for n in
            ("first", "second", "third", "fourth", "fifth", "sixth", "seventh", "eighth"))
        teasers = "".join(f"<h3><a href='/story/{i}'>{t}</a></h3><p>{d}</p>" for i, (t, d) in enumerate(CARDS_EN))
        page = (f"<html><body><article><h1>Council budget</h1>{article}"
                f"<h2>More stories</h2>{teasers}</article></body></html>")
        found = []
        original = quality._card_links

        def spy(rows, skip):
            result = original(rows, skip)
            found.append(result)
            return result

        quality._card_links = spy
        try:
            text = filter_document(page, input_format="html", article_body=True).text
            landing = filter_document(_landing(INTRO_EN, CARDS_EN), input_format="html", article_body=True).text
        finally:
            quality._card_links = original
        self.assertIn("eighth time", text)
        self.assertIn(CARDS_EN[0][1], landing)
        self.assertEqual(found[0], set())
        self.assertTrue(found[-1])

    def test_two_cards_are_not_a_grid(self):
        page = _landing(INTRO_EN, CARDS_EN[:2])
        reference = _landing(INTRO_EN, CARDS_EN[:2], action="Learn more")
        self.assertEqual(filter_document(page, input_format="html", article_body=True).text,
                         filter_document(reference, input_format="html", article_body=True).text)


def _shell(style, inner_style="display:block"):
    paragraphs = "".join(f"<p>{text}</p>" for _, text in CARDS_EN)
    return (f"<html><body><div id='app'><div style='{style}'><div style='{inner_style}'>"
            f"<article><h1>Guide</h1>{paragraphs}</article></div></div></div></body></html>")


class PageShellTest(unittest.TestCase):
    def test_outer_wrapper_hidden_until_scripts_load_is_shown(self):
        page = _shell("visibility:hidden;min-height:100vh")
        self.assertNotIn("visibility:hidden", reveal_page_shell(page))
        text = filter_document(page, input_format="html", article_body=True).text
        for _, description in CARDS_EN:
            self.assertIn(description, text)

    def test_wrapper_removed_from_layout_stays_hidden(self):
        page = _shell("display:none")
        self.assertEqual(reveal_page_shell(page), page)
        self.assertEqual(filter_document(page, input_format="html", article_body=True).text, "")

    def test_shell_below_a_removed_wrapper_stays_hidden(self):
        page = _shell("display:block", inner_style="display:none")
        page = page.replace("<div style='display:none'>", "<div style='display:none'><div style='visibility:hidden'>", 1)
        page = page.replace("</article>", "</article></div>", 1)
        self.assertEqual(reveal_page_shell(page), page)

    def test_hidden_element_after_text_is_unchanged(self):
        page = ("<html><body><p>Visible introduction.</p><div style='visibility:hidden'>"
                "<p>Secret draft text.</p></div></body></html>")
        self.assertEqual(reveal_page_shell(page), page)


class PostponedSegmentTest(unittest.TestCase):
    def test_letter_ids_and_postponed_placeholders_move(self):
        cards = "".join(f"<li>{text}</li>" for _, text in CARDS_TR)
        page = ("<html><body><main><h1>Ürün özellikleri</h1><template id=\"P:2e\"></template></main>"
                f"<div hidden id=\"S:2e\"><ul>{cards}</ul></div>"
                "<script>$RS(\"S:2e\",\"P:2e\")</script></body></html>")
        moved = reveal_segments(page)
        self.assertNotIn('id="S:2e"', moved)
        self.assertNotIn('P:2e"></template>', moved)
        self.assertLess(moved.index(CARDS_TR[0][1]), moved.index("</main>"))
        text = filter_document(page, input_format="html").text
        for _, description in CARDS_TR:
            self.assertIn(description, text)

    def test_unmatched_postponed_segment_stays_hidden(self):
        page = ("<html><body><main><h1>Title</h1><p>Visible text stays here for the reader.</p></main>"
                "<div hidden id=\"S:9z\"><p>Never placed.</p></div></body></html>")
        self.assertEqual(reveal_segments(page), page)


if __name__ == "__main__":
    unittest.main()
