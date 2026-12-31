"""Catalogues whose cards are one link each: picture, title and description."""

import unittest

from klaryon import filter_document

PROGRAMS = [
    ("Professional Certificate in Data Engineering",
     "Learn how to build reliable pipelines that move and clean data for teams across a large company."),
    ("Professional Certificate in Product Design",
     "Shape products people love by testing ideas early and turning feedback into clear design choices."),
    ("Professional Certificate in Energy Systems",
     "Study how power grids, storage and markets work together as the world moves to clean energy."),
    ("Professional Certificate in Supply Chains",
     "Plan and run supply chains that keep working when demand changes or a key supplier stops."),
    ("Professional Certificate in Machine Learning",
     "Apply modern learning methods to real business problems and judge when a model is good enough."),
]
PROGRAMS_TR = [
    ("Veri Mühendisliği Sertifika Programı",
     "Büyük bir şirketteki ekipler için veriyi taşıyan ve temizleyen güvenilir akışlar kurmayı öğrenin."),
    ("Ürün Tasarımı Sertifika Programı",
     "Fikirleri erken deneyerek ve geri bildirimi net kararlara çevirerek sevilen ürünler tasarlayın."),
    ("Enerji Sistemleri Sertifika Programı",
     "Dünya temiz enerjiye geçerken şebekelerin, depolamanın ve piyasaların birlikte nasıl çalıştığını görün."),
    ("Tedarik Zinciri Sertifika Programı",
     "Talep değiştiğinde ya da önemli bir tedarikçi durduğunda bile çalışan tedarik zincirleri planlayın."),
]


def page(programs, region="main"):
    cards = "".join(
        f"<div class='card'><a href='/p/{i}'><div><img src='/i/{i}.jpg' alt='Image'></div>"
        f"<p>{title}</p><p>{text}</p><p>This program is also available in Spanish.</p></a></div>"
        for i, (title, text) in enumerate(programs))
    return ("<html><body><nav><a href='/'>Home</a> <a href='/programs'>Programs</a> <a href='/about'>About</a></nav>"
            f"<{region}><h1>Certificate programs</h1>"
            "<p>Our certificate programs combine research with insights from experienced teachers and leaders.</p>"
            f"{cards}</{region}><footer><a href='/privacy'>Privacy</a></footer></body></html>")


def carded(source):
    """Texts kept as parts of a linked card."""
    result = filter_document(source, input_format="html", article_body=True)
    return {d.block.text.strip() for d in result.decisions if "linked_card" in d.evidence and d.action == "keep"}


class LinkedCardTest(unittest.TestCase):
    def test_titles_and_descriptions_of_linked_cards_are_kept(self):
        for programs in (PROGRAMS, PROGRAMS_TR):
            source = page(programs)
            marked = carded(source)
            text = filter_document(source, input_format="html", article_body=True).text
            for title, description in programs:
                self.assertIn(title, marked)
                self.assertIn(description, marked)
                self.assertIn(description, text)

    def test_three_cards_are_not_a_catalogue(self):
        self.assertEqual(carded(page(PROGRAMS[:3])), set())

    def test_cards_outside_the_main_container_are_left_alone(self):
        self.assertEqual(carded(page(PROGRAMS, region="div")), set())
