"""Check that a comparison table and its explanation can stay with their article."""

import unittest

from klaryon import filter_document


EN = (
    "A weather station on the river measured rainfall, soil conditions and temperature every morning throughout the entire winter.",
    "Independent observers checked each river sensor twice during the spring to ensure that rainfall measurements agreed between stations.",
    "The field team compared rainfall and temperature across three sites on the river before combining all of their observations.",
    "Weather observations by station",
    ("Station", "Rainfall", "Temperature"),
    (("South river", "Low", "Moderate"), ("East field", "Medium", "Cool"), ("North ridge", "High", "Cold")),
    "These observations show that rainfall increased along the river while the average temperature decreased towards the ridge.",
)
TR = (
    "Ekip nehir boyunca üç ayrı istasyonda yağış ve sıcaklık değerlerini her sabah aynı saatte düzenli olarak kaydetti.",
    "Bağımsız araştırmacılar ölçüm araçlarını farklı ortamlarda sınayarak bütün kayıtların güvenilir olduğunu bir kez daha doğruladı.",
    "Son aşamada aylık yağış, sıcaklık ve nehir gözlemleri bir araya getirildi ve uzmanlar bütün kayıtları karşılaştırdı.",
    "Aylık gözlemler ve kayıtlar",
    ("İstasyon", "Yağış", "Sıcaklık"),
    (("Nehir kıyısı", "Az", "Ilık"), ("Doğu ovası", "Orta", "Serin"), ("Kuzey tepesi", "Çok", "Soğuk")),
    "Elde edilen kayıtlar nehir boyunca yağış miktarı artarken ortalama sıcaklık değerinin de belirgin bir biçimde düştüğünü gösteriyor.",
)


def comparison(data=EN, *, columns=True, wrapped=False):
    first, second, third, label, keys, values, last = data
    lead = f"<p>{first}</p><p>{second}</p><p>{third}</p>"
    refs = ('<p><strong>Resources:</strong></p><ul>'
            '<li>File: <a href="/1">Monthly observations archive</a></li>'
            '<li>Notes: <a href="/2">Calibration and reporting methods</a></li>'
            '<li>License: CC0</li></ul>')
    layout = '<colgroup><col><col><col></colgroup>' if columns else ''
    headings = "".join(f"<th>{key}</th>" for key in keys)
    cell = "<td><p>{}</p></td>" if wrapped else "<td>{}</td>"
    rows = "".join("<tr>" + "".join(cell.format(c) for c in row) + "</tr>" for row in values)
    return (
        f"<article>{lead}{refs}<h2>{label}</h2><table>{layout}<thead><tr>{headings}</tr></thead>"
        f"<tbody>{rows}</tbody></table><p>{last}</p></article>"
    )


def read(source):
    return filter_document(source, input_format="html", article_body=True)


def restored(source):
    return [d.block.text for d in read(source).decisions if "comparison_grid" in d.evidence]


class ClosingTableTests(unittest.TestCase):
    def test_headers_and_cells_followed_by_interpretation_in_english_and_turkish(self):
        for data in (EN, TR):
            for columns in (False, True):
                for wrapped in (False, True):
                    source = comparison(data, columns=columns, wrapped=wrapped)
                    kept = restored(source)
                    self.assertEqual(len(kept), 12 if wrapped else 6)
                    self.assertEqual((kept[0], kept[-1]), (data[3], data[-1]))
                    self.assertNotIn("Monthly observations archive", read(source).text)

    def test_column_metadata_must_match_and_all_rows_must_be_present(self):
        for before, after in (("<col><col>", "<col>"), ("<col>", '<col span="2">'),
                              ("<col>", '<col hidden>'), ("<colgroup>", "<colgroup><colgroup>"),
                              ("<td>Cool</td>", ""), ("<td>Cool", '<td rowspan="2">Cool'),
                              ("<thead>", ""), ("<th>", "<td>"), ("</tr>", ""), ("</table>", "")):
            self.assertFalse(restored(comparison().replace(before, after, 1)), (before, after))

    def test_table_must_be_visible_non_interactive_and_free_of_promotions(self):
        for before, after in (
                ("<table>", '<table role="presentation">'), ("<table>", "<table hidden>"),
                ("<table>", "<table inert>"), ("<td>Cool", "<td contenteditable>Cool"),
                ("<td>High", "<td onclick='expand()'>High"), ("<tr>", "<tr inert>"),
                ("Medium", "<button>Medium</button>"), ("Low", '<a href="/more">Low</a>'),
                ("Low", "Buy now"), ("Low", "Sepete ekle"), ("Moderate", "Contact: team@example.test")):
            self.assertFalse(restored(comparison().replace(before, after)), after)

    def test_must_confirm_both_title_and_terms_from_surrounding_prose(self):
        source = comparison()
        for before, after in (
                (EN[3], "Travel by train"), (EN[-1], EN[0]), (EN[-1], "These observations were useful."),
                ("Rainfall</th><th>Temperature", "Transit</th><th>Materials"), ("Resources:", "Resources"), ("<ul>", "<nav><ul>"),
                ("<p>" + EN[-1], '<p class="byline">' + EN[-1])):
            self.assertFalse(restored(source.replace(before, after)), after)


def with_files(data=EN):
    source = comparison(data)
    if data is TR:
        source = source.replace("Resources:", "Proje kaynakları:").replace("File:", "Veri:")
        source = source.replace("Notes:", "Yöntem:").replace("License:", "Lisans:")
        stem = "nehir-yağış-sıcaklık"
    else:
        stem = "river-rainfall-temperature"
    return (source.replace("Monthly observations archive", f"{stem}-data.csv")
            .replace("Calibration and reporting methods", f"{stem}-methods.pdf"))


def additions(source):
    return [d.block.text for d in read(source).decisions if "comparison_resources" in d.evidence]


class ComparisonResourceTests(unittest.TestCase):
    def test_labelled_file_pairs_must_match_both_the_article_and_its_grid(self):
        for data in (EN, TR):
            source = with_files(data)
            fields = additions(source)
            self.assertEqual(len(fields), 4)
            self.assertIn("data.csv", fields[1])
            self.assertIn("methods.pdf", fields[2])
            self.assertTrue(fields[3].endswith("CC0"))
            # The destination is deliberately irrelevant.
            self.assertEqual(additions(source.replace('href="/1"', 'href="other"')), fields)

    def test_different_topic_unlinked_extra_or_single_reference(self):
        source = with_files()
        for before, after in (
                ("river-rainfall-temperature-methods.pdf", "river-mapping-archive.pdf"),
                ("methods.pdf", "data.csv"), ("Notes:", "File:"), ("Notes:", "Subscribe:"),
                ("License: CC0", "Price: 99"), ("License: CC0", "License: team@example.test"),
                ("File:", "File"), ("License: CC0", "Buy now"), ("Notes:", "Shop now:"),
                ("<strong>", ""), ("<li>Notes:", "<li><a href='/x'>Notes:</a>"),
                ("data.csv", "data.csv?user=ref"), ("data.csv", "data.csv#part")):
            self.assertFalse(additions(source.replace(before, after)), after)

    def test_no_artifact_rescue_without_confirmation(self):
        source = with_files()
        self.assertFalse(additions(comparison()))
        self.assertFalse(additions(source.replace("Rainfall", "Purchases").replace("Temperature", "Orders")))
        self.assertFalse(additions(source.replace("<table>", '<table role="presentation">')))
        self.assertFalse(additions(source.replace("License:", "Offer:")))
        self.assertFalse(additions(source.replace(EN[-1], "")))
        item = '<li>Notes: <a href="/2">river-rainfall-temperature-methods.pdf</a></li>'
        self.assertIn(item, source)
        self.assertFalse(additions(source.replace(item, "")))
