"""Keep short opening paragraphs together without pulling in neighboring credits."""

import unittest

from klaryon import filter_document
from klaryon.html import extract_html


_OPEN = (
    "Küçük bir gölde her şey değişti:",
    "İlk işareti kasım ayında çocuklar fark etti.",
    "Su kıyıdaki taşları artık örtmüyordu.",
    "Kuşlar her akşam daha uzağa gidiyordu!",
)
_BODY = (
    "Köylüler gölün son yıllarda ne kadar küçüldüğünü anlamak için eski fotoğrafları yan yana dizdi.",
    "İlk bakışta küçük görünen bu farkın yaz aylarında daha da büyüdüğünü hep birlikte gördüler.",
)


def page(opening=_OPEN, body=_BODY, tag="div"):
    return f"<{tag}>" + "".join(f"<p>{p}</p>" for p in (*opening, *body)) + f"</{tag}>"


def run(html, **options):
    return filter_document(html, input_format="html", article_body=True, **options)


def openings(html, **options):
    return [d.kept_text for d in run(html, **options).decisions if d.reasons == ("short_opening",)]


class OpeningTests(unittest.TestCase):
    def test_only_extend_the_left_edge(self):
        for tag in ("body", "main", "div", "article", "section"):
            with self.subTest(tag=tag):
                html = "<nav>Home</nav><h2>Local desk</h2>" + page(tag=tag)
                result = run(html)
                self.assertEqual(openings(html), list(_OPEN[:2]))
                self.assertEqual([d.kept_text for d in result.decisions if d.kept_text], list(_OPEN + _BODY))
                self.assertEqual(result.decisions[2].block.article.lead_paragraphs, 6)
                self.assertEqual(result.decisions[2].evidence, ("no_terminal",))
                old = filter_document(html, input_format="html")
                self.assertNotIn(_OPEN[0], old.text)
                self.assertTrue(all(b.article is None for b in extract_html(html)))
                self.assertEqual([d.block.text for d in old.decisions], [d.block.text for d in result.decisions])

    def test_short_siblings_in_a_layout_column(self):
        html = page().replace('<div>', '<div class="column-widget-area">')
        html = html.replace("kasım", "<em>kasım</em>")
        self.assertEqual(openings(html), list(_OPEN[:2]))
        self.assertEqual(run(html, review_noise=True).text, run(html).text)
        for label in ("share", "sponsored", "author-bio", "article-caption", "ad-column", "promo"):
            with self.subTest(label=label):
                self.assertFalse(openings(html.replace("column-widget-area", label)))

    def test_article_can_start_with_a_question(self):
        start = (
            "Why has the water almost disappeared?",
            "We started looking for the answer in June.",
            "Clouds rolled over the hill again.",
            "Nobody remembered such a dry season.",
        )
        self.assertEqual(openings(page(start)), list(start[:2]))
        self.assertEqual(openings(page(start[1:])), list(start[1:2]))
        self.assertFalse(openings(page(start[2:])))

    def test_two_short_sentences_can_form_one_lead(self):
        opening = ("Küçük ekip bir değişiklik fark etti:", "İlk gün suda balık gören olmadı.")
        self.assertEqual(openings(page(opening)), [opening[0]])
        self.assertFalse(openings(page(("Ekip bir değişiklik fark etti:", opening[1]))))

    def test_two_paragraphs_with_independent_support(self):
        for case in (
            page(body=_BODY[:1]), page(body=_BODY[:1] * 2), page(_OPEN[:1] * 4),
            page(_OPEN[:1] + ("A caption.",) + _OPEN[2:]),
            page(body=(_BODY[0], _OPEN[1], _BODY[1])),
            page().replace("</p><p>", "</p></div><div><p>", 2),
            page().replace("</p><p>", "<br><br>", 2),
            page().replace("<div>", "<div><h3>Some other material</h3>"),
            page().replace("</div>", ""),
        ):
            with self.subTest(case=case):
                self.assertFalse(openings(case))

    def test_skip_credits_calls_to_action_and_contacts(self):
        for text in (
            "This report was written by several local authors.",
            "Updated by the editorial staff today.",
            "The last revision was on 2025-02-03.",
            "Photo by a member of the class.",
            "Subscribe to our new weekly newsletter.",
            "Özel teklifler için hemen üye olun.",
            "Yazar: Gezi ve doğa haberleri ekibi.",
            "Yayınlayan: Okulun yerel haberler ve medya grubu.",
            "Güncelleme: Haber merkezi hafta sonu görevlisi.",
            "Bir sorun varsa bize staff@example.org adresinden ulaşın.",
            'The <a href="/next">related story</a> covers the lakeside.',
            "A little water is <code>left</code> today.",
            "A little water is <button>left</button> today.",
            'A little water is <img src="pic.jpg">left today.',
        ):
            for masked in (True, False):
                with self.subTest(text=text, masked=masked):
                    self.assertFalse(openings(page((text,) + _OPEN[1:]), mask_contacts=masked))

    def test_second_group_cannot_expand_an_unrelated_body(self):
        article = "<main>" + "".join(f"<p>{_BODY[1]} {i}.</p>" for i in range(12)) + "</main>"
        menu = "<nav>" + "".join(f"<p>Menu {i}</p>" for i in range(20)) + "</nav>"
        self.assertFalse(openings(page() + menu + article))
        self.assertFalse(openings(article + menu + page()))
        self.assertFalse(openings("<aside>" + page() + "</aside>"))
