"""Keep instructional text separate from transient status and choice controls."""
import unittest

from klaryon import filter_document


def _source(tr=False, *, repeat=True, number=2, label='class="input-error"', control=True, extra="",
            quote=False):
    if tr:
        title = "Yağış kayıtlarını bulma"
        step = "Sorgu bölümünde önce bölgeyi seçin ve hemen ardından görmek istediğiniz ölçüm istasyonunun adını yazın."
        intro = "Sistemde çok sayıda istasyon bulunduğundan arama yapmak için önce ölçüm yapılan bölgeyi belirlemeniz gerekir."
        action = "Yakındaki istasyonları bul"
        separator = "veya"
        feedback = "Bu seçenek şu anda kullanılamıyor. Tarayıcı ayarlarını denetleyip yeniden deneyin."
        heading = "İstasyonun aylık verilerini görüntüleyin"
        tip = "Bunun için arama sonuçlarından ilgili satırı seçin."
    else:
        title = "Find rainfall records"
        step = "Use the search field to look for the name of the station in the selected region."
        intro = "The archive contains many stations so it is useful to narrow the search to a single region first."
        action = "Find nearby stations"
        separator = "or"
        feedback = "This option is currently unavailable. You can check the browser settings and try again."
        heading = "View monthly totals from the station"
        tip = "Select the corresponding row from the search results."
    button = f"<button>{action}</button>" if control else action
    message = feedback + " " + (tip if repeat else "")
    if quote:
        message = "“" + message + "”"
    return (f'<article><p>{intro}</p><section><h2>1. {title}</h2><p>{step}</p>'
            f'<div>{separator}</div><div>{button}</div><div {label}>{message}{extra}</div></section>'
            f'<section><h2>{number}. {heading}</h2><p>{tip}</p></section></article>'), tip, action


def _read(source):
    return filter_document(source, input_format="html", article_body=True)


class GuidedControlTests(unittest.TestCase):
    def test_show_the_repeated_instruction_once_in_its_own_step(self):
        for tr in (False, True):
            for label in ('class="input-error"', 'class="arama-hata"', 'role="alert"'):
                with self.subTest(tr=tr, label=label):
                    h, tip, label_text = _source(tr, label=label)
                    result = _read(h)
                    self.assertEqual(result.text.count(tip), 1)
                    self.assertNotIn(label_text, result.text)
                    self.assertIn("2. ", result.text)
                    self.assertEqual(sum("field_feedback" in d.evidence for d in result.decisions), 3)

    def test_reattach_instruction_after_an_empty_dynamic_label(self):
        for tr in (False, True):
            h, tip, _ = _source(tr)
            source = h.replace("</div></section>", "</div><div>State:</div></section>")
            result = _read(source)
            self.assertEqual(result.text.count(tip), 1)
            self.assertEqual(sum("step_instruction" in d.evidence for d in result.decisions), 2)
            self.assertNotIn("State:", result.text)

    def test_do_not_treat_unrelated_or_incomplete_material_as_feedback(self):
        for options in (dict(repeat=False), dict(number=4), dict(label=""), dict(control=False),
                        dict(extra=" 12"), dict(quote=True), dict(extra="<code>value</code>")):
            with self.subTest(options=options):
                source, _, _ = _source(**options)
                result = _read(source)
                self.assertFalse(any("field_feedback" in d.evidence for d in result.decisions))

    def test_no_matching_across_different_articles(self):
        source, _, _ = _source()
        changed = source.replace("</section><section>", "</section></article><article><section>")
        self.assertFalse(any("field_feedback" in d.evidence for d in _read(changed).decisions))
