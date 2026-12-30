"""Preserve full prose while separating a signed image and its neighboring writer card."""

import unittest

from klaryon import filter_document, filter_markdown


EN = (
    "How soil affects the light reflected from a forest floor",
    "The field team prepares its optical equipment under the trees along the western boundary of the forest.",
    "By ", "Alex D. West", "By ", "Robin Lane", "Guest Writer",
    "Robin Lane is a professor of ecology at the Coastal Research Institute.",
    (
        "The new measurements were taken before the rain reached the forest and the results were independently verified.",
        "A second team visited the same part of the valley and collected samples under several species of trees.",
        "The investigators compared the patterns along the river with their earlier observations on the hillside.",
        "They also ran a separate trial with a series of lights to check whether the sensors had changed during the afternoon.",
    ),
)
TR = (
    "Orman zemininden yansıyan ışık ve toprağın etkisi",
    "Araştırmacılar ormanın batı sınırındaki ağaçların altında ışık ölçümü için gerekli cihazları hazırlıyor.",
    "Fotoğraf: ", "Ayça Özer", "Yazan: ", "Deniz Kaya", "Konuk Yazar",
    "Deniz Kaya Kıyı Araştırma Enstitüsünde ekoloji alanında öğretim üyesidir.",
    (
        "Ekip yağmur ormana ulaşmadan önce ölçümleri tamamladı ve elde edilen sonuçları bağımsız araştırmacılar da inceledi.",
        "Aynı vadide görev yapan ikinci ekip ise farklı ağaç türlerinin altında topraktan örnekler alarak bunları sınıflandırdı.",
        "Araştırmacılar nehir boyunca gözledikleri renk değişimlerini daha önce yamaçta yaptıkları gözlemlerle karşılaştırdı.",
        "Öğleden sonra kullanılan algılayıcıların değişip değişmediğini anlamak için ışık kaynakları ile yeni bir deney yapıldı.",
    ),
)


def page(data=EN, repeat=True):
    title, alt, label, artist, prefix, writer, role, bio, body = data
    content = "".join(f"<p>{s}</p>" for s in body)
    end = f"<p>{bio}</p>" if repeat else ""
    return (
        f'<div><h1>{title}</h1><div><img src="field.jpg" alt="{alt}">'
        f'<div><span>{alt}</span> <span>{label}<a href="/credit">{artist}</a></span></div></div>'
        f'<div><span>{prefix}<a href="/writer">{writer}</a>, {role}</span><div>{bio}</div></div>'
        f'<div>{content}{end}</div></div>'
    )


def read(source):
    return filter_document(source, input_format="html", article_body=True)


class FrontPhotoTests(unittest.TestCase):
    def test_real_closing_attribution_survives_deduplication(self):
        for data in (EN, TR):
            source = page(data)
            result = read(source)
            self.assertEqual(result.text.splitlines()[-1], data[7])
            self.assertEqual(result.text.count(data[7]), 1)
            self.assertEqual([d.reasons for d in result.decisions[1:4]],
                             [("article_caption",), ("article_metadata",), ("article_bio",)])
            self.assertTrue(all(d.action == "review" for d in result.decisions[1:4]))
            self.assertEqual([d.kept_text for d in result.decisions if d.kept_text], [*data[8], data[7]])
            md = filter_markdown(source).markdown
            self.assertEqual(md.count(data[7]), 1)
            self.assertIn(data[0], md)
            self.assertNotIn(data[3], md)
            self.assertNotIn(data[0], filter_markdown(source, include_title=False).markdown)
            self.assertNotIn(data[0], filter_markdown(source + "<h1>Another story</h1>").markdown)

    def test_no_closing_attribution_is_invented(self):
        for data in (EN, TR):
            r = read(page(data, repeat=False))
            self.assertEqual([d.kept_text for d in r.decisions if d.kept_text], list(data[8]))

    def test_preserve_inconsistent_sources_and_factual_sentences(self):
        for before, after in (
                ('alt="The field', 'alt="A field'), ('src="field.jpg"', 'src=""'),
                ("<img ", "<img hidden "), ("<img ", '<img role="presentation" '),
                ("<img ", '<img height="1" '), ("<img ", '<img src="second.jpg"><img '),
                ('href="/credit"', 'href=""'), ('href="/writer"', 'href="#"'),
                ('href="/writer"', 'href="/writer" rel="sponsored"'),
                ("<img ", '<img onclick="request()" '), ("<a ", '<a onclick="request()" '),
                ("<h1>", "<h3>"), ("Guest Writer", "Guest Lecture"),
                ("Alex D. West", "Robin Lane"), ("Robin Lane", "Morgan Lane"),
                ("By <a", "With <a"), ("</span></div></div>", " added details.</span></div></div>"),
                (EN[7], "Robin Lane is not a professor at the Coastal Research Institute."),
                (EN[7], "Robin Lane measured an unexpected change across all the samples."),
                (EN[7], "Robin Lane is a professor who analyzed 120 new samples."),
                (EN[7], "Robin Lane is a professor who found strong evidence against the popular theory."),
                (EN[7], "Robin Lane is a professor with evidence that overturns the model."),
                (EN[7], "Robin Lane is a professor of ecology. She issued the report.")):
            with self.subTest(before=before, after=after):
                r = read(page().replace(before, after, 1))
                self.assertFalse(any(d.reasons == ("article_bio",) for d in r.decisions))
                self.assertIn(EN[8][-1], r.text)

    def test_turkish_research_claims_and_missing_anchors(self):
        for source in (
                page(TR).replace("Konuk Yazar", "Yeni Sonuçlar"),
                page(TR).replace(TR[7], "Deniz Kaya araştırma sırasında birden fazla örnek toplamıştır.", 1),
                page(TR).replace(TR[7], "Deniz Kaya üniversitede öğretim üyesi değildir.", 1),
                page(TR).replace(TR[8][1], "Özet"),
                page(TR).replace("Fotoğraf: ", "Kaynaklar ")):
            self.assertFalse(any(d.reasons == ("article_bio",) for d in read(source).decisions))

    def test_keep_denials_counts_and_reported_results(self):
        for caption in (
                "The field team did not prepare its equipment for the weather along the eastern edge of the forest.",
                "The field team prepares 42 optical devices under the trees along the western boundary of the forest."):
            result = read(page(EN, False).replace(EN[1], caption))
            self.assertIn(caption, result.text)
        bio = "Deniz Kaya araştırma sonuçlarını açıklayan bir öğretim üyesidir."
        self.assertIn(bio, read(page(TR, False).replace(TR[7], bio)).text)
