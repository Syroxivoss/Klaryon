"""Keep both publisher disclosures with a recoverable introduction."""

import unittest

from klaryon import filter_document


ENGLISH = (
    "<h1>Coastal wetlands after winter storms</h1>"
    "<p>Recent surveys of the coastal wetlands provide clear evidence that local drainage systems "
    "and forest soils respond differently when unusually heavy winter storms arrive early</p>"
    "<p>In partnership with</p><p>Author</p><p><a href='#name'>Avery Stone | Sponsored</a></p>"
    "<p>Publication date February 29, 2024 Categories</p><ul><li><a href='#area'>Water</a></li></ul>"
    "<p>Measurements from these coastal wetlands have grown more reliable since the first surveys "
    "of the eastern shore in the early spring.</p>"
    "<p>During winter our team checks drainage systems near each sampling station and visits "
    "the forest to record changes in the soils after storms.</p>"
)
TURKISH = (
    "<h1>Orman toprağı ve mevsimsel yağışlar</h1>"
    "<p>Bu yıl kıyıda orman toprağı üzerinde yapılan ölçümler yağışlar sonrasında akarsu havzalarında "
    "biriken su miktarının ilkbahar ayında önceki yıllara göre çok daha fazla arttığını gösteriyor</p>"
    "<p>İş birliği ile</p><p>Yazar:</p><p><a href='#yazar'>Ekin Çağlayan | Sponsorlu</a></p>"
    "<p>Yayın tarihi 29 Şubat 2024 Kategoriler</p><ul><li><a href='#iklim'>İklim</a></li></ul>"
    "<p>Köyün hemen dışında bulunan bir istasyonda yapılan ölçümler eğimli yerlerde orman toprağı "
    "ile su arasındaki ilişkiye ışık tutuyor.</p>"
    "<p>Geçen yıl ilkbahar ayında kıyıda yağışlar arttı ve akarsu seviyeleri birkaç gün boyunca "
    "beklenenden daha hızlı yükseldi.</p>"
)


def read(page):
    return filter_document(page, input_format="html", article_body=True)


class PartnershipTests(unittest.TestCase):
    def test_introduction_and_disclosures_remain_together(self):
        for source, label, author in ((ENGLISH, "In partnership with", "Avery Stone | Sponsored"),
                                      (TURKISH, "İş birliği ile", "Ekin Çağlayan | Sponsorlu")):
            result = read(source)
            self.assertEqual(result.decisions[1].reasons, ("standfirst",))
            self.assertTrue(all(d.reasons == ("content_disclosure",) for d in result.decisions[2:5]))
            self.assertEqual(result.decisions[2].kept_text, label)
            self.assertEqual(result.decisions[4].kept_text, author)
            self.assertTrue(all(not d.kept_text for d in result.decisions[5:7]))
            self.assertTrue(result.text.startswith(result.decisions[1].block.text + "\n\n" + label))

    def test_incomplete_disclosures_and_sales_prompts_remain_out(self):
        for page in (ENGLISH.replace("February 29, 2024", "February 29, 2023"),
                     ENGLISH.replace("Author", "Newsletter"), ENGLISH.replace(" | Sponsored", ""),
                     ENGLISH.replace("Avery Stone", "Shop Now"), ENGLISH.replace("Avery Stone", "Visit Us"),
                     ENGLISH.replace("Recent surveys", "Book now for recent surveys"),
                     ENGLISH.replace("wetlands after", "flights after").replace("Coastal", "Cheaper"),
                     ENGLISH.replace("Avery Stone", "team@example.org"),
                     TURKISH.replace("29 Şubat", "31 Şubat"), TURKISH.replace("Sponsorlu", "Hemen al"),
                     TURKISH.replace("Ekin Çağlayan", "Bize Ulaşın"),
                     TURKISH.replace("Orman toprağı ve", "En ucuz orman toprağı ve"),
                     TURKISH.replace("Yazar:", "<code>Yazar:</code>"),
                     TURKISH.replace("Kategoriler", "Özet"), TURKISH.replace("Bu yıl", "Hemen başvurun bu yıl"),
                     TURKISH.replace("Orman toprağı ve mevsimsel yağışlar", "Günlük bülten ve son haberler")):
            with self.subTest(page=page[:66]):
                r = read(page)
                self.assertNotIn(("standfirst",), [d.reasons for d in r.decisions])
                self.assertNotIn(("content_disclosure",), [d.reasons for d in r.decisions])
