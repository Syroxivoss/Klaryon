"""Inline link boxes in line-broken layouts and Turkish interface phrases."""

import unittest

from klaryon import filter_document

_TR = [
    "Merkez Bankası, Aralık ayı toplantısında politika faizini yüzde 47,5 seviyesinde sabit tuttu.",
    "Kurul, enflasyonun ana eğiliminde belirgin bir yavaşlama görülene kadar sıkı duruşun korunacağını açıkladı.",
    "Ekonomistlerin büyük bölümü kararın beklentilerle uyumlu olduğunu, ancak ilk çeyrekte indirim ihtimalinin arttığını belirtti.",
    "Açıklamada, kredi büyümesinin hedeflenen aralıkta seyrettiği ve iç talebin dengelenmeye başladığı vurgulandı.",
    "Bankanın bir sonraki toplantısı 23 Ocak'ta yapılacak.",
]
_EN = [
    "The central bank held its policy rate at 47.5 percent at its December meeting on Thursday.",
    "The committee said tight policy would remain until the underlying trend of inflation slows clearly.",
    "Most economists said the decision matched expectations, but a first quarter cut has become more likely.",
    "The statement stressed that loan growth remained within the target range and demand had begun to balance.",
    "The bank's next meeting will take place on January 23.",
]
_BOX = {
    "tr": "<div class='ilgili-haber'><strong>İLGİLİ HABER</strong> <a href='/h/2'>Dolar güne yükselişle başladı</a></div>",
    "en": "<div class='related'><strong>RELATED</strong> <a href='/h/2'>Dollar opens higher on Friday</a></div>",
}


def _page(paragraphs, box, at=2, tail=""):
    text = "<br><br>".join(paragraphs[:at]) + box + "<br><br>".join(paragraphs[at:])
    return (f"<html><body><div id='content'><h1>Rates</h1><div class='detail'>{text}</div>{tail}"
            "</div><footer><a href='/kunye'>Künye</a> <a href='/about'>About</a></footer></body></html>")


class InlineBoxTest(unittest.TestCase):
    def test_single_box_inside_line_broken_prose_keeps_both_halves(self):
        for lang, paragraphs in (("tr", _TR), ("en", _EN)):
            for article_body in (False, True):
                result = filter_document(_page(paragraphs, _BOX[lang]), input_format="html",
                                         article_body=article_body)
                for sentence in paragraphs:
                    self.assertIn(sentence, result.text, (lang, article_body))
                self.assertNotIn("güne yükselişle" if lang == "tr" else "opens higher", result.text)

    def test_box_before_a_single_paragraph_is_no_bridge(self):
        # One prose paragraph after the box is not enough evidence of a continuing article.
        for lang, paragraphs in (("tr", _TR), ("en", _EN)):
            result = filter_document(_page(paragraphs[:4], _BOX[lang], at=3), input_format="html")
            last = next(d for d in result.decisions if d.block.text == paragraphs[3])
            self.assertEqual((last.action, last.reasons), ("review", ("detached_from_body",)))
            self.assertNotIn("güne yükselişle" if lang == "tr" else "opens higher", result.text)

    def test_two_linked_paragraphs_still_end_the_span(self):
        box = _BOX["en"] + "<div class='related'><a href='/a'>Markets</a> <a href='/b'>Bonds</a></div>"
        text = filter_document(_page(_EN, box), input_format="html").text
        self.assertNotIn("Markets Bonds", text)


class TurkishInterfaceTest(unittest.TestCase):
    def test_sentences_about_advertising_and_accounts_survive(self):
        prose = [
            "Reklam sektörü 2025 yılında yüzde 20 büyüdü ve yeni yatırımlar geldi.",
            "Abone olmak isteyen okurlar için yeni bir paket sunuldu, fiyatı açıklanmadı.",
            "Giriş yapan kullanıcılar ilk ay ücretsiz deneme alacak ve sonra karar verecek.",
            "Sponsorlu içerik kurallarının sıkılaştırılması bekleniyor.",
        ]
        page = "<article>" + "".join(f"<p>{s}</p>" for s in prose) + "</article>"
        text = filter_document(page, input_format="html").text
        for sentence in prose:
            self.assertIn(sentence, text)

    def test_turkish_interface_phrases_are_interface_text(self):
        for phrase in ("Tüm hakları saklıdır.", "ÇEREZLERİ KABUL ET", "Çerez politikası",
                       "Sitemizde çerezler kullanılmaktadır."):
            body = "".join(f"<p>{s}</p>" for s in _TR)
            for page in (f"<article>{body}</article><div><p>{phrase}</p></div>",
                         f"<article>{body}<p>{phrase}</p></article>"):
                self.assertNotIn(phrase, filter_document(page, input_format="html").text)


if __name__ == "__main__":
    unittest.main()
