"""Article interruptions with only some of each headline hyperlinked."""
import unittest

from klaryon import filter_document


def _story(*, label="ilgili-haberler", en=False, extra="", links=True, dense=False):
    if en:
        title = "More recommended reading"
        items = [("Local parks", "will get a new bus stop this summer"),
                 ("How the river trail was designed", "near the city"),
                 ("The university opens its library", "next month"),
                 ("Our city", "welcomes a different theatre company")]
        first = "The team checked the gauges every morning and compared them with the daily records of two nearby weather stations."
        last = "The second measurement did not confirm the initial report and the final value remained at 37 degrees throughout the day."
    else:
        title = "İLGİLİ HABERLER"
        items = [("Yeni hat", "yarın iki farklı güzergâhta hizmete giriyor"),
                 ("Kentin ilk halk kütüphanesi", "kapılarını açtı"),
                 ("Yeni sahil yürüyüş yolu", "bugün açıldı"),
                 ("Kampüs", "ilk kez büyük bir sergiye ev sahipliği yapıyor")]
        first = "Ekip sabah saatlerinde cihazları tekrar kontrol etti ve ölçümleri yakındaki iki istasyonun günlük raporlarıyla karşılaştırdı."
        last = "İkinci ölçüm ilk sonucu doğrulamadı ve gün boyunca kaydedilen son sıcaklık değeri 37 derecenin altında kaldı."
    parts = [f"<article><p>{first}</p><section class='{label}'><h2>{title}</h2>{extra}<ul>"]
    for i, (a, b) in enumerate(items):
        prefix = f"<a href='/{i}'>{a}</a>" if links else a
        parts.append(f"<li>{prefix} {b}{' ' + first if dense else ''}</li>")
    parts.append(f"</ul></section><p>{last}</p></article>")
    return filter_document("".join(parts), input_format="html", article_body=True)


class MixedRecommendationTests(unittest.TestCase):
    def test_partly_linked_cards_do_not_interrupt_real_prose(self):
        for label in ("ilgili-haberler", "İLGİLİ_HABERLER", "benzerHaberler", "önerilen-yazılar",
                      "article-recirc", "recirculation", "recommended-news"):
            with self.subTest(label=label):
                result = _story(label=label, en=label.isascii() and "Haberler" not in label)
                self.assertTrue(result.decisions[0].kept_text)
                self.assertIn("37", result.decisions[-1].kept_text)
                self.assertTrue(all(not d.kept_text for d in result.decisions[1:-1]))
                self.assertEqual(result.decisions[1].reasons, ("related_links",))

    def test_class_is_weak_evidence(self):
        for options in (dict(dense=True), dict(links=False), dict(label="reading-content"),
                        dict(label="unrelated"), dict(label="ilgili-araştırma")):
            with self.subTest(options=options):
                result = _story(**options)
                self.assertFalse(any("related_links" in d.reasons for d in result.decisions))
                self.assertIn("Yeni hat", result.text)

    def test_prose_in_a_labeled_container_with_two_references_survives(self):
        extra = ('<p>The trial showed that forty two participants in the first group finished both tasks. '
                 'We repeated this measurement twice before recording the final result.</p>'
                 '<p><a href="/reference">Reference one</a></p><p><a href="/another">Reference two</a></p>')
        self.assertIn("forty two participants", _story(label="recirc", extra=extra).text)

    def test_repeated_linked_headlines_can_each_carry_a_dense_teaser(self):
        lead = "All readings from both stations were accepted after two independent checks by the research team."
        body = ["The new bridge opened after many months of work along the northern bank of the river.",
                "The library received more than three thousand new titles from local readers and donors last month."]
        for label in ("recirculation", "ilgili-haberler", "related-stories"):
            cards = "".join(f'<h3><a href="/{i}">News item {i}</a></h3><p>{s}</p>' for i, s in enumerate(body))
            html = f'<article><p>{lead}</p><section class="{label}">{cards}</section></article>'
            result = filter_document(html, input_format="html", article_body=True)
            self.assertEqual(result.text, lead)

    def test_do_not_discard_unlinked_examples(self):
        for sample in ("<pre>    print(value)</pre>", "<table><tr><td>Unit</td><td>12</td></tr></table>"):
            result = _story(extra=sample)
            self.assertIn("print" if "pre" in sample else "Unit", result.text)
            self.assertIn("37", result.text)
