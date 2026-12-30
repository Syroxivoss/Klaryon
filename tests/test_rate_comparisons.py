"""Count and percentage pairs in repeated comparison fields."""
import unittest

from klaryon import filter_document
from klaryon.sections import _consistent_rate


def comparisons(tr=False):
    subjects = ("Böcekler", "Kuşlar", "Bitkiler") if tr else ("Insects", "Birds", "Plants")
    labels = ("Alanlar", "Vadi", "Kıyı") if tr else ("Study areas", "Valley", "Coast")
    total = "Toplam 200 örnek" if tr else "out of 200 samples"
    intro = (
        "Son üç yılda bu bölgede gözlem yapan araştırmacılar farklı yaşam alanlarındaki örnekleri inceledi."
        if tr else
        "Independent survey teams studied the samples from two habitats over the last three years."
    )
    parts = ["<article>", f"<p>{intro}</p>"]
    for i, name in enumerate(subjects):
        description = (
            f"{name} için seçilen bölgelerde inceleme yapan ekipler, sıcaklık ve nem değerlerini de kaydetti."
            if tr else f"The team that studied the {name} group returned in the summer to record the new conditions."
        )
        parts.append(f"<p>{description}</p><section><h2>{name}</h2><h3>{labels[0]}</h3>")
        for j, label in enumerate(labels[1:]):
            n = 21 + i * 10 + j * 20
            rate = f"%{n // 2},5" if tr else f"{n // 2}.5%"
            parts.append(f"<div><h4>{label}</h4><div>{n} ({rate})</div><div>{total}</div></div>")
        parts.append("</section>")
    return "".join(parts) + "</article>"


def read(source):
    return filter_document(source, input_format="html", article_body=True)


class ComparisonRateTests(unittest.TestCase):
    def test_rounding_and_number_formats(self):
        for rate, total in (("1,005 (50.25%)", "out of 2,000 samples"), ("1.005 (%50,25)", "Toplam 2.000 örnek"),
                            ("2 (66.7%)", "of 3"), ("0 (%0)", "Toplam 200"), ("24 (100%)", "total 24")):
            self.assertTrue(_consistent_rate(rate, total))
        for rate in ("1 (16.8%)", "7 (116.67%)", "1 (16.7)", "1 (%16.7%)", "-1 (16.7%)", "9" * 4000 + " (1%)"):
            self.assertFalse(_consistent_rate(rate, "of 6"))
        self.assertFalse(_consistent_rate("0 (0%)", "total 0"))

    def test_distinct_records_keep_quantities_under_each_name(self):
        for tr in (False, True):
            result = read(comparisons(tr))
            total = "Toplam 200 örnek" if tr else "out of 200 samples"
            self.assertEqual(result.text.count(total), 6)
            self.assertIn("Kıyı\n\n61 (%30,5)" if tr else "Coast\n\n61 (30.5%)", result.text)
            self.assertTrue(any("verified_rate" in d.evidence for d in result.decisions))

    def test_invalid_or_untrusted_pair_disqualifies_short_series(self):
        for old, new in (("61 (30.5%)", "61 (31.5%)"), ("61 (30.5%)", "41 (30.5%)"),
                         ("Study areas", "Subscribe"), ("Study areas", "Discount"),
                         ("Study areas", "Reklam"), ("Valley", "Coast"),
                         ("<div>41 (20.5%)", "<div hidden>41 (20.5%)"),
                         ("61 (30.5%)", '<a href="/rate">61 (30.5%)</a>'),
                         ("<h4>", "<h3>")):
            with self.subTest(old=old, new=new):
                source = comparisons().replace(old, new)
                self.assertFalse(any("verified_rate" in d.evidence for d in read(source).decisions))
