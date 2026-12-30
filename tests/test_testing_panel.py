"""Separate publisher promotion from substantive editorial disclosures."""
import unittest

from klaryon import filter_document, filter_markdown


NOTICE = "Our editors independently choose products. We may earn a commission when you buy through our links."
TR_NOTICE = "Ürünleri editörlerimiz bağımsız olarak seçer. Bağlantılarımız üzerinden alışveriş yaparsanız komisyon kazanabiliriz."
EN = (
    "Choosing a lamp for a desk", NOTICE, "Why should you trust us?",
    "Our goal is to help you choose a useful light. Our experts test every lamp before publication.",
    "How we test products",
    "In our first trial the light reached every corner of a wide desk without creating any shadows.",
    "The second lamp produced a softer light but made small letters harder to read in the evening.",
)
TR = (
    "Masa lambası seçerken dikkat edilecekler", TR_NOTICE, "Bize neden güvenmelisiniz?",
    "Amacımız doğru ışığı seçmenize yardımcı olmak. Ekibimiz her ürünü dikkatle test eder.",
    "Ürünleri nasıl test ediyoruz?",
    "İlk denemede geniş masanın her köşesine ulaşan ışık kitapların üzerinde gölge bırakmadı.",
    "İkinci lamba daha yumuşak bir ışık verdi ancak akşam saatlerinde küçük harfleri okumak zorlaştı.",
)


def story(parts=EN):
    name, note, title, intro, link, a, b = parts
    return (f'<main><h1>{name}</h1><p>{note}</p><section><h2>{title}</h2><p>{intro}</p>'
            f'<p><a href="/process">{link}</a></p></section><p>{a}</p><p>{b}</p></main>')


def notices(source):
    content = filter_document(source, input_format="html", article_body=True)
    return [d.block.text for d in content.decisions
            if d.action == "review" and d.reasons == ("article_promotion",) and "publisher_notice" in d.evidence]


class TestingPanelTests(unittest.TestCase):
    def test_only_a_complete_introductory_panel_moves_to_review(self):
        for parts in (EN, TR):
            with self.subTest(title=parts[0]):
                source = story(parts)
                result = filter_markdown(source)
                self.assertEqual(notices(source), list(parts[1:4]))
                self.assertEqual(result.body.text, "\n\n".join(parts[-2:]))
                self.assertIn(parts[0], result.markdown)
                self.assertNotIn(parts[1], result.markdown)
                self.assertIn(parts[1], filter_document(source, input_format="html").text)

    def test_a_named_organization_must_also_sign_its_own_statement(self):
        source = story().replace(EN[2], "Why trust our team?")
        self.assertFalse(notices(source))
        signed = source.replace("Our goal", "Our team’s mission")
        self.assertEqual(len(notices(signed)), 3)
        self.assertFalse(notices(signed.replace("team’s", "desk’s")))

    def test_technical_claims_and_unconfirmed_disclosures_are_protected(self):
        for before, after in (
            ("a commission", "a commission of 3%"), (NOTICE, f"“{NOTICE}”"),
            ("useful light", "light for 24 hours"), ("useful light", "light, not a battery"),
            ("every lamp", "<code>every lamp</code>"), ("every lamp", "“every lamp”"),
            (EN[4], "How to choose the right lamp"), (EN[4], "Read more"),
            ('<a href="/process">' + EN[4] + '</a>', EN[4]), (EN[6], EN[5]), (EN[5], ""),
            ("<h1>", "<h2>"), ("<section>", "</main><article><section>"),
            (EN[2], "Why trust this measurement?"), ("<p>" + NOTICE, "<p>" + EN[6] + "</p><p>" + NOTICE),
        ):
            with self.subTest(replacement=after):
                self.assertEqual(notices(story().replace(before, after)), [])
        self.assertFalse(notices(story(TR).replace("her ürünü", "12 ürünü")))
        self.assertFalse(notices(story(TR).replace("doğru ışığı", "hiçbir ışığı")))
