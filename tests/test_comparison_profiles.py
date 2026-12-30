"""Distinguish parallel comparison sections from repeated marketing cards."""
import unittest

from klaryon import filter_document, filter_markdown


def _record(n: int, tr: bool) -> str:
    if tr:
        name = ("Yayla İstasyonu", "Nehir İstasyonu", "Orman İstasyonu")[n - 1]
        fields = ("Temel bilgiler", "Ölçüm sonuçları", "Güçlü ve zayıf yönler", "Artılar", "Eksiler")
        facts = (f"Yükseklik: {n * 10} metre", f"Kat: {n}", "Süre: " + ("iki", "üç", "iki")[n - 1])
        subject = ("kuzey yamacında", "dere yatağında", "sık ağaçların arasında")[n - 1]
        intro = f"{name} {subject} yapılan düzenli yağış ölçümleri için tasarlandı ve kış aylarında bile kullanılabiliyor."
        second = f"Gönüllüler {subject} biriken suyun yüksekliğini her hafta ölçüp arşivde saklamak üzere kayıt tutuyor."
        plus = f"Yağış {subject} izlenebiliyor"
        other = f"Ölçüm {n} günde tamamlanıyor"
        minus = f"Bakım için {n} kişi gerekli"
    else:
        name = ("Hill Observatory", "River Observatory", "Forest Observatory")[n - 1]
        fields = ("Fast facts", "Measurement results", "Strengths and weaknesses", "Strengths", "Weaknesses")
        facts = (f"Altitude: {n * 10} metres", f"Floor: {n}", "Duration: " + ("two", "three", "two")[n - 1])
        subject = ("on the northern slope", "near the river bed", "between the trees")[n - 1]
        intro = f"{name} was built to measure rainfall {subject} and runs throughout the winter months."
        second = f"Each week our volunteers return to record the level of water {subject} for the local archive."
        plus = f"Records available {subject}"
        other = f"Results in {n} days"
        minus = f"Maintenance requires {n} volunteers"
    values = "".join(f"<li>{fact}</li>" for fact in facts)
    return (f'<section><h2>{n}. <a href="/item/{n}">{name}</a></h2>'
            f'<h3>{fields[0]}</h3><ul>{values}</ul><h3>{fields[1]}</h3>'
            f'<p>{intro}</p><p>{second}</p><h3>{fields[2]}</h3>'
            f'<p><b>{fields[3]}</b></p><ul><li>{plus}</li><li>{other}</li></ul>'
            f'<p><strong>{fields[4]}</strong></p><ul><li>{minus}</li></ul></section>')


def _source(tr=False):
    return "<article>" + "".join(_record(i, tr) for i in range(1, 4)) + "</article>"


def _read(source):
    return filter_document(source, input_format="html", article_body=True)


class ComparisonProfileTests(unittest.TestCase):
    def test_repeated_labels_belong_to_distinct_sections(self):
        for tr in (True, False):
            with self.subTest(tr=tr):
                page = _source(tr)
                result = _read(page)
                md = filter_markdown(page)
                self.assertEqual(md.body.text, result.text)
                sub = "Ölçüm sonuçları" if tr else "Measurement results"
                self.assertEqual(md.markdown.count("### " + sub), 3)
                self.assertRegex(md.markdown, r"(?m)^## 3\\?\. ")
                self.assertIn("Bakım için 3 kişi gerekli" if tr else "Maintenance requires 3 volunteers",
                              result.text)
                self.assertEqual(result.text.count("Süre: iki" if tr else "Duration: two"), 2)
                for label in (("Artılar", "Eksiler") if tr else ("Strengths", "Weaknesses")):
                    self.assertEqual(result.text.splitlines().count(label), 3)

    def test_incomplete_or_promotional_cards_do_not_restore_linked_titles(self):
        for original, replacement in (
            ("3. ", "4. "), ("/item/3", "/item/2"), ("Forest Observatory", "River Observatory"),
            ("3. <a", '3. <a rel="sponsored"'), ("<b>Strengths</b>", "<b>Buy now</b>"),
            ("<h3>Fast facts", "<h3>Subscribe"), ("<h3>Measurement results", "<h3>Abone ol"),
            ("<li>Duration: two", "<li>Sign up: now"), ("<strong>Weaknesses</strong>", "Weaknesses"),
            ("<li>Results in 3 days", '<li><a href="/offer">Go</a> Results in 3 days'),
            ("<p>Forest Observatory", "<p>Station C"),
        ):
            with self.subTest(original=original, replacement=replacement):
                result = _read(_source().replace(original, replacement))
                self.assertNotIn("numbered_heading", [d.reasons[0] for d in result.decisions])

    def test_repeated_facts_need_independent_value_columns(self):
        page = _source().replace("Floor: 3", "Floor: 1").replace("Floor: 2", "Floor: 1")
        page = page.replace("Duration: three", "Duration: two")
        self.assertEqual(_read(page).text.count("Duration: two"), 1)


def _offers(tr=False, *, credit=False, after=""):
    parts = []
    for n in range(1, 4):
        fragment = _record(n, tr)
        name = fragment.partition('">')[2].partition("</a>")[0]
        if tr:
            offer = f"<p>Başlangıç fiyatı: {n * 10},00 TL</p><p>Güncel fırsat</p><p>%20 indirim fırsatı</p>"
            action = f"{name} inceleyin"
            learn = f'Daha fazla bilgi için yeni <a href="/reviews/{n}">{name} yazısını</a> okuyun.'
            image = f'Görsel kaynağı: Yerel fotoğrafçı <a href="/credits/{n}">{name} arşivi</a>.'
            fragment = fragment.replace(f"Yükseklik: {n * 10} metre", f"Fiyat: ₺{n * 10} aylık")
        else:
            offer = f"<p>Starting at ${n * 10}.00</p><p>Special offer</p><p>Get 20% off your first month!</p>"
            action = f"Try {name}"
            learn = f'Learn more about our services in this <a href="/reviews/{n}">{name} review</a>.'
            image = f'Image from the local station archive <a href="/credits/{n}">{name} collection</a>.'
            fragment = fragment.replace(f"Altitude: {n * 10} metres", f"Cost: ${n * 10} per month")
        if credit:
            fragment = fragment.replace("</h2>", f"</h2><p>{image}</p>")
        footer = offer + f'<p><a href="/start/{n}">{action}</a></p><p>{learn}</p>' + after
        parts.append(fragment.replace("</section>", footer + "</section>"))
    return ("<article><p>Our team compared the stations and returned to measure the rainfall across the region.</p>"
            "<p>The following records show the methods used at each location during our visits in September.</p>"
            + "".join(parts) +
            "<p>The team returned to the stations the following summer to compare the rainfall on the slopes.</p>"
            "<p>At that point we published the final measurements to allow other teams to check the monthly results.</p>"
            "</article>")


def _panels(source):
    result = _read(source)
    return [d.block.text for d in result.decisions if "comparison_panel" in d.evidence]


class ComparisonPanelTests(unittest.TestCase):
    def test_advertised_price_requires_same_currency_and_amount_in_a_retained_cost_field(self):
        for tr in (True, False):
            page = _offers(tr)
            result = _read(page)
            self.assertIn("Fiyat: ₺10" if tr else "Cost: $10", result.text)
            self.assertNotIn("Başlangıç fiyatı:" if tr else "Starting at", result.text)
            self.assertNotIn("%20 indirim" if tr else "Get 20% off", result.text)
            self.assertNotIn("Daha fazla bilgi" if tr else "Learn more", result.text)
            self.assertIn("Bakım için 3 kişi gerekli" if tr else "Maintenance requires 3 volunteers",
                          result.text)
            for change in (("€10" if tr else "£10"), ("₺100" if tr else "$100"), ("₺10,25" if tr else "$10.25")):
                changed = page.replace("₺10" if tr else "$10 per", change if tr else change + " per")
                with self.subTest(tr=tr, change=change):
                    self.assertIn("Başlangıç fiyatı: 10,00 TL" if tr else "Starting at $10.00",
                                  _read(changed).text)

    def test_unique_prose_and_numerical_claims_do_not_match_a_repeated_call(self):
        for tr in (True, False):
            text = "Daha fazla bilgi" if tr else "Learn more"
            name = "Nehir İstasyonu" if tr else "River Observatory"
            page = _offers(tr)
            for change in (page.replace(text, text + " 2024"),
                           page.replace(text, text + (" değil" if tr else " not")),
                           page.replace(name + " inceleyin" if tr else "Try " + name, "Explore")):
                with self.subTest(tr=tr):
                    self.assertFalse(_panels(change))
                    self.assertIn(text, _read(change).text)

    def test_linked_credits_need_the_repeated_layout_and_a_source_label(self):
        for tr in (True, False):
            page = _offers(tr, credit=True)
            prefix = "Görsel kaynağı" if tr else "Image from"
            self.assertEqual(sum(t.startswith(prefix) for t in _panels(page)), 3)
            for label in ("Figure", prefix + " 7 km", prefix + " not"):
                result = _read(page.replace(prefix, label))
                self.assertFalse(any(d.block.text.startswith(label) and "comparison_panel" in d.evidence
                                     for d in result.decisions))
        citation = _offers(credit=True).replace("the local station", "local station")
        citation = citation.replace("collection</a>.", "2020 review</a>.")
        self.assertIn("2020 review.", " ".join(_panels(citation)))

    def test_keep_independent_explanations_and_conditions(self):
        claim = "We measured both stations and observed a change of 12 percent over three months."
        source = _offers(after=f"<p>{claim}</p>")
        self.assertIn(claim, _read(source).text)
        for negative in ("Get 20% off is not a guaranteed rate.", "Get 20% off if you cannot attend.",
                         "Get 20% off a service. We measured two rates for comparison."):
            result = _read(_offers().replace("Get 20% off your first month!", negative))
            self.assertIn(negative, result.text)
