"""A negative assertion should survive weak layout evidence in either language."""
import unittest

from klaryon.sentences import has_number_or_negation


class NegationTests(unittest.TestCase):
    def test_common_standalone_negatives_and_inflections(self):
        for claim in (
            "There is no measured increase.", "It wasn't cloudy.", "They can’t agree.",
            "Bu bir ölçüm değildir.", "Değişiklik yoktur.", "Hiç yağmur yağmadı.",
            "Kullanmayın.", "Sistemi kapatmayın.", "Yeni bir ölçüm görünmüyor.",
            "Verileri silmeyin.", "Sorun olmadı.", "Nedenini bilmiyoruz.",
            "HAYIR.", "Çözüm bulunmadı.", "Kontrol grubunda da etki görülmedi.",
            "Bu çalışmada olmayan kayıtlar", "Hiçbiri uygun değil.", "ASLA",
            "Yağış %5 arttı.",
        ):
            with self.subTest(claim=claim):
                self.assertTrue(has_number_or_negation(claim))

    def test_preserve_word_boundaries_and_positive_requests(self):
        for phrase in (
            "Notable climate patterns", "Northern stations", "Noisy measurements",
            "Düzenli deneme sürümü", "Hizmeti ücretsiz kullanın.", "Verileri indirin.",
            "Katılım formunu doldurun.", "Yeni üyelik", "Yokuş boyunca yükseldi.",
            "Oran artıyor.", "Ölçüm gözlemcisi", "Kayıtları denetleyin.", "Veri yayımlayın.",
        ):
            with self.subTest(phrase=phrase):
                self.assertFalse(has_number_or_negation(phrase))
