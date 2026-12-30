"""A numerical summary can be verified independently of nearby links and sales controls."""

import unittest

from klaryon import filter_document, filter_markdown


def page(tr=False):
    if tr:
        title = "Yöntemlerin karşılaştırılması"
        intro = ("Aynı koşulları sağlamak için dört laboratuvara da aynı örnekleri gönderdik ve "
                 "<a href='/details'>ölçüm sonuçlarını</a> aşağıda özetledik:")
        names = ["Kıyı Araştırma Merkezi", "Kuzey Ölçüm İstasyonu", "Vadi Gözlem Merkezi", "Orman Ölçüm Alanı"]
        credit, tag, icon, button = "Örnek", "Puan", "logosu", "Bilgi iste"
        heading = "Ölçüm yöntemleri"
        follow = ("İkinci turda yeni bir cihaz kullandık ve gözlemleri önceki ay aynı yerde "
                  "toplanan örneklerle karşılaştırdık.")
    else:
        title = "Comparison of methods"
        intro = ("Each laboratory received identical samples from the field and recorded the "
                 "<a href='/details'>test results</a> summarized in this list:")
        names = ["Coastal Research Station", "Northern Weather Station", "Valley Survey Centre", "Forest Test Site"]
        credit, tag, icon, button = "Sample", "Rating", "logo", "Request details"
        heading = "Measurement methods"
        follow = ("In a second round, we tested the new equipment against observations recorded on the "
                  "same sites during the previous month.")
    start = ("Ormanlık alanlarda yüzey sıcaklıklarının mevsimlere göre değişimini ölçmek için aynı bölgede beş kez deneme yaptık."
             if tr else "We wanted to understand how the surface temperatures in forested areas change during different seasons.")
    method = ("Veriler sayısal olarak aktarılırken ilk iki gözlem arasındaki farkı her cihaz için ayrı bir sütuna kaydettik."
              if tr else "While transferring the readings we entered the difference between the first two measurements in a separate column.")
    end = ("Her cihaz için seçilen gözlem süresinin önemli olduğu sonucuna varıldı ve yeni kayıtlar ekibe sunuldu."
           if tr else "The duration of observation proved to be important for each device and the final records were shared with the team.")
    setup = ("Araştırma ekibi ilk denemeden önce örnekleri ayrı ayrı inceledi ve her biri için yeni bir kayıt numarası oluşturdu."
             if tr else "The scientists checked the samples independently before the experiment and assigned different numbers to them.")
    lines = [f"<article><p>{start}</p><p>{setup}</p><h2>{title}</h2><p>{intro}</p><div><ol>"]
    scores = ["4.5", "4.1", "4.75", "3.6"]
    for i, (name, score) in enumerate(zip(names, scores)):
        rating = "5 üzerinden " + score.replace(".", ",") + " puan" if tr else f"{score} out of 5 stars"
        lines.append(f'<li><a href="#r{i}">{name}</a>: {rating}</li>')
    lines.append("</ol></div>")
    for i, (name, score) in enumerate(zip(names, scores)):
        lines.append(f'<div id="r{i}"><div>{credit} {i + 1}</div><div><a href="/chart{i}">'
                     f'<img src="chart{i}.png" alt="{name} {icon}"></a></div>'
                     f'<div>{tag} <a href="/score{i}">{score} / 5</a></div>'
                     f'<p><a href="/more{i}">{button}</a></p></div>')
    lines.append(f"<h2>{heading}</h2><p>{follow}</p><p>{method}</p><p>{end}</p></article>")
    return "".join(lines)


def read(source):
    return filter_document(source, input_format="html", article_body=True)


def recovered(source):
    return [d.block.text for d in read(source).decisions if d.reasons == ("scored_index",)]


class ScoreCardTests(unittest.TestCase):
    def test_verify_all_rows_in_both_languages(self):
        for tr in (False, True):
            source = page(tr)
            result = read(source)
            items = [d for d in result.decisions if d.block.kind == "list"]
            self.assertEqual(len(items), 4)
            self.assertTrue(all(d.action == "keep" for d in items))
            self.assertEqual(len(recovered(source)), 4)
            self.assertNotIn("Bilgi iste" if tr else "Request details", result.text)
            self.assertNotIn(" / 5", result.text)
            md = filter_markdown(source).markdown
            for number, item in enumerate(items, 1):
                self.assertIn(f"{number}. {item.block.text}", md)
            self.assertNotIn("chart0", repr(result))

    def test_evidence_must_agree_with_each_row_in_order(self):
        for a, b in (
                ("4.1 / 5", "4.15 / 5"), ("4.75 / 5", "4.75 / 10"), ("4.5 / 5", "4.5"),
                ("Northern Weather Station logo", "Coastal Research Station logo"),
                ("Valley Survey Centre logo", "Valley Survey logo"), ("Site logo", "Site"),
                ("<img ", "<img hidden "), ("<img ", '<img width="1" '),
                ("<img ", '<img aria-hidden="true" '), ("chart1.png", ""),
                ("Rating ", "Recommended "), ("</ol>", "</ol><p>See below</p>"),
                ("<h2>Measurement", "<h3>Measurement"), ("list:", "list."),
                ("Comparison of methods", "Sponsored rankings"),
                ("<ol>", "<nav><ol>"), ("<ol>", "<aside><ol>")):
            with self.subTest(before=a, after=b):
                self.assertFalse(recovered(page().replace(a, b, 1)))

    def test_turkish_advertising_missing_images_and_inconsistent_values(self):
        for a, b in (("Yöntemlerin", "Reklam"), ("4,75", "4,1"), ("5 üzerinden", "10 üzerinden"),
                     ("Merkezi logosu", "Bölgesi logosu"), ("Puan ", "İndirim ")):
            self.assertFalse(recovered(page(True).replace(a, b, 1)), a)

    def test_promotions_and_controls_cannot_confirm_a_score(self):
        for a, b in (
                ("<ol>", '<ol class="promoted-list">'), ("<ol>", '<ol aria-label="Advertisement">'),
                ("Comparison of methods", "Partner offers"), ("Comparison of methods", "Featured deals"),
                ('id="r1"', 'id="r1" class="sponsored"'), ('id="r3"', 'id="r3" class="advertorial"'),
                ("<img ", '<img role="presentation" '), ("<img ", '<img style="display:none" '),
                ('href="/chart1"', 'href=""'), ('href="/chart1"', 'role="button" href="/chart1"')):
            self.assertFalse(recovered(page().replace(a, b, 1)), b)
        for label in ("ilgili-haberler", "tanıtım", "sponsorlu", "teklif"):
            self.assertFalse(recovered(page(True).replace('id="r2"', f'id="r2" class="{label}"')), label)

    def test_late_logo_cannot_confirm_a_previous_card(self):
        source = page()
        image = '<a href="/chart1"><img src="chart1.png" alt="Northern Weather Station logo"></a>'
        malformed = source.replace(image, "").replace('<div id="r2">', '<div id="r2">' + image)
        self.assertFalse(recovered(malformed))
