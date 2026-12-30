"""A reference can cover the result of a study inside a list of findings."""
import unittest

from klaryon import filter_document, filter_markdown


EN = (
    "Three long studies of public libraries compared the results of different approaches to evening opening times:",
    'One study compared the <a href="/doors">opening times of the library</a> with the hours students were in class.',
    'The researchers counted the <a href="/visits">visits by nearby residents</a> in the first month of the semester.',
    'A later report found that <a href="/hours">keeping libraries open later increased the number of books returned</a> each week.',
    "The role of the library",
    "All three libraries introduced a new timetable for evening visitors at the beginning of the following term.",
)
TR = (
    "Kütüphanelerin akşam saatlerinde açık kalması konusunda yapılan araştırmalarda aşağıdaki bulgular elde edildi:",
    'İlk araştırma <a href="/doors">kütüphanenin açık olduğu günleri</a> öğrencilerin ders programlarıyla birlikte ele aldı.',
    'İkinci rapor dönem başında <a href="/visits">yakın çevredeki okurların ziyaretlerini</a> her gün tek tek kaydetti.',
    'Son çalışmada <a href="/hours">kütüphanelerin daha geç kapanmasının zamanında geri verilen kitapların sayısını</a> artırdığı görüldü.',
    "Kütüphanelerin yeni işleyişi",
    "Üç kütüphane de ertesi yılın başında akşam saatlerinde gelen okurlar için yeni bir takvim uygulamaya başladı.",
)


def page(data=EN):
    lead, a, b, c, title, body = data
    return (f"<article><p>{lead}</p><ul><li>{a}</li><li>{b}</li><li>{c}</li></ul>"
            f"<h2>{title}</h2><p>{body}</p></article>")


def recovered(source):
    result = filter_document(source, input_format="html", article_body=True)
    return [d.block.text for d in result.decisions if d.action == "keep" and d.reasons == ("linked_item",)]


class CitedListTests(unittest.TestCase):
    def test_a_long_cited_finding_stays_in_the_list(self):
        for data in EN, TR:
            with self.subTest(heading=data[4]):
                source = page(data)
                output = filter_markdown(source)
                self.assertEqual(len(recovered(source)), 1)
                self.assertIn(data[3].partition(">")[2].partition("<")[0], output.body.text)
                self.assertIn(recovered(source)[0], output.markdown)
                self.assertNotIn("/hours", output.markdown)

    def test_long_links_still_need_an_independent_attribution(self):
        for old, new in (
            ("Son çalışmada", "Bu bölümde"), ("artırdığı görüldü.", "arttı."),
            ("Son çalışmada", "Araştırma"), ("Son çalışmada", "Son çalışmada abone olun"),
        ):
            with self.subTest(replacement=new):
                self.assertFalse(recovered(page(TR).replace(old, new)))

    def test_missing_context_or_advertising_must_not_enable_restoration(self):
        for old, new in (
            ("One study", "The team"), ("A later report", "The team"),
            ('href="/visits"', 'href="/doors"'), ('href="/hours"', 'rel="sponsored" href="/hours"'),
            ('href="/visits"', 'rel="ugc" href="/visits"'), ("<ul>", '<ul class="related-links">'),
            ("<li>", '<li class="ad">'), ("<ul>", "<aside><ul>"), ("each week.", "each week"),
            ("each week.", "each week. Click here."), ("</ul><h2>", "</ul></article><article><h2>"),
            ("times:", "times."), ("<li>" + EN[2], "</ul><ul><li>" + EN[2]), ("</ul>", "</ul><div>"),
            (EN[-1], ""), ("the semester.", "<code>the semester</code>."),
            ("<li>" + EN[1] + "</li>", ""),
        ):
            with self.subTest(old=old, new=new):
                self.assertFalse(recovered(page().replace(old, new)))
        for marker in ("İlgili haber", "Reklamdır", "Sponsorlu yazı", "Benzer içerik", "Devamını okuyun"):
            with self.subTest(marker=marker):
                self.assertFalse(recovered(page(TR).replace("Son çalışmada", marker + " Son çalışmada")))
        for marker in ("Hemen satın alın.", "İlgili haberler.", "Sponsorlu içerik.", "Reklamdır."):
            with self.subTest(marker=marker):
                self.assertFalse(recovered(page(TR).replace("görüldü.", "görüldü. " + marker)))
