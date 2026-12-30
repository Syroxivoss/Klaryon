"""Restore the heading before the first retained description, never its attribution."""

import unittest

from klaryon import filter_document, filter_markdown


HEADINGS = (
    "A raised platform can protect a collection of small instruments when a new flood reaches the northern bank.",
    "A floating barrier can limit the movement of leaves and branches near the old bridge in autumn.",
    "A covered walkway gives the research group a route through the tall grass during the colder months.",
)
LEADS = (
    "The engineers found traces of water on the equipment when they returned to measure the depth of the stream after the storm.",
    "On warmer days the current moves through the second opening and carries most of the larger objects towards the field nearby.",
    "People now have an opportunity to study the migration of birds without leaving footprints or disturbing the natural habitat.",
)
TURKISH = (
    "Yeni bir taşkın sırasında kuzey kıyısında duran hassas ölçüm aletlerini su seviyesinden yüksekte tutan ahşap bir düzenek.",
    "Yaprakların ve ağaç dallarının eski köprünün yanında birikmesini önlemek için derenin iki yakasına bağlı yüzen bir engel.",
    "Soğuk aylarda araştırma ekibinin uzun otların arasından güvenle geçmesini sağlayan üzeri kapalı dar bir yürüyüş yolu.",
)

TURKISH_LEADS = (
    "Mühendisler fırtınadan sonra derinliği yeniden ölçmek üzere dereye geldiklerinde aletlerin üzerinde önceki haftadan kalma su izleri buldular.",
    "Sıcak havalarda ikinci açıklıktan geçen akıntı büyük nesnelerin çoğunu yakındaki tarlaya doğru taşıdığı için burada inceleme yapıldı.",
    "Kuşların göçünü incelemek isteyenler artık ayak izi bırakmadan ve çevredeki doğal yaşamı rahatsız etmeden bu yolu kullanabiliyor.",
)


def page(titles=HEADINGS, leads=LEADS, numbers=(1, 2, 3)):
    pieces = []
    for i, (title, lead) in enumerate(zip(titles, leads, strict=True)):
        pieces.append(f'<h2>{numbers[i]}. {title}</h2><p><a href="/credit">Archive {i} copyright holder</a></p>')
        pieces.append(f"<p>{lead}</p>")
    return "<article>" + "".join(pieces) + "</article>"


def read(source):
    return filter_document(source, article_body=True, input_format="html")


class OpeningSeriesTests(unittest.TestCase):
    def test_only_the_heading_crosses_the_credit(self):
        for titles, prose in ((HEADINGS, LEADS), (TURKISH, TURKISH_LEADS)):
            with self.subTest(title=titles[0]):
                source = page(titles, prose)
                result = read(source)
                self.assertEqual(result.decisions[0].reasons, ("numbered_heading",))
                for i, (title, lead) in enumerate(zip(titles, prose, strict=True)):
                    self.assertIn(f"{i + 1}. {title}\n\n{lead}", result.text)
                self.assertNotIn("copyright", result.text)
                rendered = filter_markdown(source)
                self.assertTrue(rendered.markdown.startswith("## 1"))
                self.assertIn(titles[0], rendered.markdown)
                self.assertNotIn("copyright", rendered.markdown)

    def test_protect_unrelated_headings_and_exclude_unsupported_runs(self):
        for source in (
            page(HEADINGS[:2], LEADS[:2]), page(numbers=(1, 3, 4)), page(numbers=(2, 3, 4)),
            page().replace("<h2>3.", "<h3>3.").replace(HEADINGS[2] + "</h2>", HEADINGS[2] + "</h3>"),
            page().replace(HEADINGS[1], HEADINGS[0]), page().replace(LEADS[1], LEADS[2]),
            page().replace("1. A raised", "1. Subscribe now for a raised"),
            page().replace("1. A raised", "1. Satın al A raised"),
            page().replace(HEADINGS[0], "An unrelated guide."),
            page().replace(HEADINGS[0], f'<a href="/">1. {HEADINGS[0]}</a>'),
            page().replace(HEADINGS[0], HEADINGS[0] + " Contact staff@example.org."),
            page().replace(HEADINGS[0], HEADINGS[0] + " <code>value()</code>"),
            page().replace("<h2>2.", "<hr><pre>example</pre><h2>2."),
            page().replace("<h2>2.", "</article><article><h2>2."),
        ):
            with self.subTest(source=source):
                self.assertNotIn(("numbered_heading",), [d.reasons for d in read(source).decisions])
