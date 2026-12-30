"""A class alone never makes a pane the end of the page."""
import unittest

from klaryon import filter_document, filter_markdown


_INTRO = (
    "At the beginning of each season the volunteers cleaned the rain gauges and repaired the wooden walkways.",
    "The visitors returned the following spring to compare their notes with the figures in the local archive.",
)
_TURKISH_INTRO = (
    "Her mevsimin başında gönüllüler yağış ölçüm araçlarını temizleyip eski ahşap yürüyüş yollarını onardı.",
    "Ziyaretçiler bir sonraki baharda notlarını kasabanın arşivindeki verilerle karşılaştırmak için geri döndü.",
)
_TEXT = (
    "Our publication brings together local reporting and commentary from the communities along the coast.",
    "Yayınımız kıyı boyunca yer alan kasabalardan gelen haberleri ve köylerden gelen öyküleri bir araya getirir.",
)
_CONTACT = ("Contact us", "Bize ulaşın")
_HEADINGS = ("Tools for growing teams", "Gelişen ekipler için araçlar")
_FEATURES = ("Quick setup|Monthly reports|Archive management", "Hızlı kurulum|Aylık rapor|Arşiv yönetimi")
_ACTION = ("Get started for free", "Ücretsiz deneyin")
_CARD = ("No credit card required.", "Kredi kartı gerekmez.")


def _promo(i: int) -> str:
    items = "".join(f"<li>{x}</li>" for x in _FEATURES[i].split("|"))
    return (f"<h2>{_HEADINGS[i]}</h2><ul>{items}</ul>"
            f'<p><a href="#trial">{_ACTION[i]}</a></p><p>{_CARD[i]}</p>')


def _about(i: int) -> str:
    return f'<p>{_TEXT[i]}</p><p>{_CONTACT[i]}: <a href="#editor">Editorial team</a></p>'


def _source(box: str, label="lower-footer", *, following="", intro=_INTRO, credit="© Editorial Group"):
    lead = "".join(f"<p>{text}</p>" for text in intro)
    return f'<div>{lead}</div><div class="{label}">{box}</div><p>{credit}</p>{following}'


def _read(source: str):
    return filter_document(source, input_format="html", article_body=True)


def _reviews(source: str) -> set[str]:
    return {d.block.text for d in _read(source).decisions if "article_promotion" in d.reasons}


class FooterTests(unittest.TestCase):
    def test_final_footer_with_separate_support_contact_and_copyright(self):
        for i in range(2):
            for wrapper in ("footer-info", "page_footer_wrapper", "local-tools colophon"):
                with self.subTest(i=i, wrapper=wrapper):
                    lead = _TURKISH_INTRO if i else _INTRO
                    source = _source(_about(i), wrapper, intro=lead)
                    self.assertIn(_TEXT[i], _reviews(source))
                    self.assertEqual(_read(source).text, "\n\n".join(lead))
                    self.assertNotIn(_TEXT[i], filter_markdown(source).markdown)

    def test_trial_requires_a_heading_parallel_features_and_a_linked_action(self):
        for i in range(2):
            with self.subTest(i=i):
                lead = _TURKISH_INTRO if i else _INTRO
                source = _source(_promo(i), intro=lead, following='<nav><a href="#about">Index</a></nav>')
                self.assertIn(_HEADINGS[i], _reviews(source))
                self.assertTrue(set(_FEATURES[i].split("|")).issubset(_reviews(source)))
                self.assertEqual(_read(source).text, "\n\n".join(lead))
                self.assertNotIn(_HEADINGS[i], filter_markdown(source).markdown)

    def test_names_do_not_replace_the_end_of_page_checks(self):
        for i in range(2):
            for change in ({"label": "layout"}, {"label": "foofooterbar"}, {"credit": "Another section"},
                           {"intro": _INTRO[:1]}, {"intro": (_INTRO[0],) * 3},
                           {"following": f"<p>{_INTRO[1]}</p>"}, {"following": "<pre>x = 3</pre>"},
                           {"following": "<article><p>The story continues here.</p></article>"}):
                with self.subTest(i=i, change=change):
                    self.assertNotIn(_TEXT[i], _reviews(_source(_about(i), **change)))
                    self.assertNotIn(_HEADINGS[i], _reviews(_source(_promo(i), **change)))

    def test_protect_claims_and_actual_instructions(self):
        for value in ("“Our editors are here.” ", "In 2008 ", "We measured a change. ", "Not everyone agrees. ",
                      "Bu kesin değildir. ", "Sonuçları inceledik. ", "Bu veri değişmiyor. ", "<code>visible</code> "):
            i = int(value.startswith(("Bu", "Sonuçları")))
            with self.subTest(value=value):
                box = _about(i).replace(_TEXT[i], value + _TEXT[i])
                self.assertIn(_TEXT[i], _read(_source(box)).text)
        for original, change in (("Quick setup", "Install version 3"), (_ACTION[0], "Read the report"),
                                 (_CARD[0], "Credit card required.")):
            self.assertNotIn(_HEADINGS[0], _reviews(_source(_promo(0).replace(original, change))))
