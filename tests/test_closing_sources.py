"""Article attribution and separate records in Turkish and English."""

import unittest

from klaryon import filter_document


BODY = (
    "<p>Water levels were checked across the wetland before and after the new channel was opened.</p>"
    "<p>The group reported these observations during a meeting held in the middle of June.</p>"
)
TR_BODY = (
    "<p>Yeni kanalın açılmasından önce ve sonra sulak alanın birçok noktasında su seviyesi ölçüldü.</p>"
    "<p>Ekip bu ilginç sonuçları haziran ayında yapılan bir toplantıda yerel halkla ve tüm basın çalışanları ile paylaştı.</p>"
)
CITE = "L. Reed et al. 2018. Water flow in forest soils and nearby wetlands. Nature Reports. 51 (3); doi: 10.0000/q.123"
TR_CITE = "Ç. Kaya ve ark. 2020. Orman toprağında su akışı üzerine bir araştırma. Su Bilimi Dergisi. DOI: 10.0000/k.125"
CARD = (
    '<div><p>More information: L. Reed et al, Water flow in forest soils and nearby wetlands, '
    'Notes on Open Field Research (2022). DOI: <a href="#paper">10.0000/soil</a></p>'
    '<p>The North Valley Institute of Biological Field Research has more about <a href="#flow">water flow in wetlands</a>.</p>'
    '<div>Journal information: <a href="#journal">Notes on Open Field Research</a></div></div>'
    '<div>Provided by Example Research Centre</div>'
)
TR_CARD = (
    '<div><p>Ayrıntılı bilgi: Ç. Kaya ve ark., Orman toprağı ile yakın sulak alanlarda su akışı, '
    'Doğa ve Toprak Bilimleri Dergisi (2022). DOI: <a href="#dergi">10.0000/alan</a></p>'
    '<p>Orman toprağı ile sulak alanlarda su akışı hakkında daha fazla bilgi için <a href="#su">Su Enstitüsü</a>.</p>'
    '<div>Dergi bilgisi: <a href="#bilim">Doğa ve Toprak Bilimleri Dergisi</a></div></div>'
    '<div>Kaynak: Örnek Araştırma Merkezi</div>'
)
PRINT = (
    '<p>Copyright © 2024 <a href="#credit">Sea News</a>. All rights reserved.</p>'
    '<div class="print-only"><p>The printed copy of this report includes both the date of publication and a separate cover page for offline use.</p></div>'
)


def read(html):
    return filter_document(f"<article><div>{html}</div></article>", input_format="html", article_body=True)


def notes(html):
    return [d for d in read(html).decisions if "source_record" in d.evidence]


class ClosingSourceTests(unittest.TestCase):
    def test_separate_bibliographic_record_preserves_reporting(self):
        for body, item in ((BODY, CITE), (TR_BODY, TR_CITE)):
            html = body + f"<p>_____</p><p>{item}</p>"
            decisions = notes(html)
            self.assertEqual([d.block.text for d in decisions], ["_____", item])
            self.assertTrue(all(d.action == "review" and d.reasons == ("article_references",) for d in decisions))
            self.assertEqual(read(html).text, read(body).text)

    def test_full_source_card_retains_authorship_and_journal_in_audit(self):
        for body, card in ((BODY, CARD), (TR_BODY, TR_CARD)):
            html = body + card + PRINT
            decisions = notes(html)
            self.assertEqual([d.reasons[0] for d in decisions],
                             ["article_references", "article_provenance", "article_provenance"])
            self.assertTrue(all(d.action == "review" for d in decisions))
            self.assertEqual(read(html).text, read(body).text)
            self.assertIn("10.0000/", decisions[0].block.text)

    def test_identifiers_by_themselves_are_insufficient(self):
        for cite in (CITE.replace("2018. ", ""), CITE.replace("2018.", "2018 found"),
                     "J. Birch et al. 2018. Water levels fell during our annual survey. DOI: 10.0000/abc", CITE.replace("et al.", "observed"),
                     CITE.replace("Water flow", "No water flow"), CITE.replace("2018.", "2022?"),
                     CITE.replace("doi:", "Ref:"), CITE + " with a revised estimate.",
                     CITE.replace("flow", "<code>flow</code>"), CITE.replace("soils", "lab@example.org"),
                     TR_CITE.replace("su akışı", "su akışı yoktur")):
            with self.subTest(citation=cite):
                self.assertFalse(notes(BODY + f"<p>_____</p><p>{cite}</p>"))
        for html in (BODY + f"<p>{CITE}</p>", BODY + f"<p>_____</p><p>{CITE}</p>" + TR_BODY,
                     BODY + f"<p>_____</p><div><p>{CITE}</p></div>",
                     BODY + f"<p>_____</p><p>More information: {CITE}</p>",
                     BODY + f"<p>_____</p></div></article><article><div><p>{CITE}</p>"):
            self.assertFalse(notes(html))

    def test_preserve_incomplete_or_ambiguous_sources(self):
        for card in (CARD, CARD.replace("Journal information", "Results") + PRINT,
                     CARD.replace("2022", "new") + PRINT, CARD.replace("Provided by", "Disputed by") + PRINT,
                     CARD.replace("water flow", "no water flow") + PRINT,
                     TR_CARD.replace("Örnek", "İlk 5") + PRINT, TR_CARD.replace("Dergi", "Konu") + PRINT,
                     CARD.split("<div>Journal")[0] + "</div>" + PRINT):
            with self.subTest(markup=card):
                self.assertFalse(notes(BODY + card))
