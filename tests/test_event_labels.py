"""Dated, linked event labels with full descriptions should survive alongside month headings."""

import unittest

from klaryon import filter_document, filter_markdown
from klaryon.opening import event_date


EN = (
    "April", "May",
    ("Coast", "International Conference on Long Term Coastal Observations", "Estuary"),
    ("April 10-12, 2026", "May 2–5, 2026", "May 31-June 2, 2026"),
    "Brighton, England",
    (
        "The local group will share its seasonal measurements and introduce a method for monitoring the salt levels around the bay.",
        "Several independent research teams will compare coastal observations and explain how to record the progress of marine restoration.",
        "The last meeting examines how tidal movements affect the growth of aquatic plants at the mouth of a river.",
    ),
)
TR = (
    "Nisan", "Mayıs",
    ("Kıyı", "Uluslararası Uzun Dönemli Kıyı Gözlemleri Araştırma Konferansı", "Haliç"),
    ("10-12 Nisan 2026", "2–5 Mayıs 2026", "31 Mayıs-2 Haziran 2026"),
    "İzmir, Türkiye",
    (
        "Bölgedeki araştırma grubu mevsimsel ölçümlerini paylaşacak ve körfezdeki tuzluluk oranının nasıl izleneceğini anlatacak.",
        "Bağımsız araştırma ekipleri kıyı gözlemlerini karşılaştıracak ve denizdeki iyileşmenin nasıl kaydedileceğini açıklayacak.",
        "Son toplantıda deniz seviyesinde görülen değişikliklerin akarsu ağzındaki bitkilerin gelişimini nasıl etkilediği incelenecek.",
    ),
)


def page(data=EN, repeated=False):
    a, b, names, days, place, descriptions = data
    before = f"<h3>{b}</h3><p>{descriptions[-1]} Our previous report covered different conditions.</p>" if repeated else ""
    out = [f"<article><div>{before}<h2>2026</h2><h3>{a}</h3>"]
    for i, (name, day, body) in enumerate(zip(names, days, descriptions)):
        if i == 1:
            out.append(f"<h3>{b}</h3>")
        out.append(f'<p><a href="/event{i}"><strong>{name}</strong></a>: {day} | {place}</p><p>{body}</p>')
    return "".join(out) + "</div></article>"


def extracted(source):
    return filter_document(source, input_format="html", article_body=True)


def restored(source):
    return [d.block.text for d in extracted(source).decisions if d.reasons == ("event_label",)]


class EventLabelTests(unittest.TestCase):
    def test_calendar_leading_a_page_recovers_its_year_and_first_event(self):
        for data in (EN, TR):
            with self.subTest(month=data[1]):
                label = f"{data[2][1]}: {data[3][1]} | {data[4]}"
                first = f"{data[2][0]}: {data[3][0]} | {data[4]}"
                self.assertEqual(restored(page(data)), ["2026", data[0], first, label])
                result = extracted(page(data))
                self.assertIn(label, result.text)
                self.assertTrue(all(item in result.text for item in data[-1]))
                md = filter_markdown(page(data)).markdown
                self.assertTrue(md.startswith(f"## 2026\n\n### {data[0]}\n\n{first}"))
                self.assertIn(label, md)

    def test_unconfirmed_year_cannot_extend_the_body(self):
        for before, after in (("2026</h2>", "2027</h2>"), ("<h2>2026</h2>", "<h4>2026</h4>"),
                              ("<h2>2026</h2>", ""), ("<h3>April", "<h3>June")):
            with self.subTest(after=after):
                self.assertFalse(restored(page().replace(before, after)))

    def test_repeated_month_heading_annotates_a_different_event(self):
        for data in (EN, TR):
            src = page(data, repeated=True)
            label = f"{data[2][1]}: {data[3][1]} | {data[4]}"
            self.assertEqual(restored(src), [data[1], label])
            self.assertEqual(filter_markdown(src).markdown.count("### " + data[1] + "\n"), 2)

    def test_out_of_order_wrong_month_damaged_target_and_missing_prose(self):
        for before, after in (
                ("May 2–5", "June 2–5"), ("May 2–5", "May 14–5"), ("May 2–5, 2026", "May 2–5, 2027"),
                ("May 31-June 2", "May 1-2"), ("April 10-12", "April 31"),
                ("<h3>May</h3>", "<h3>Updates</h3>"), ('href="/event1"', 'href=""'),
                ('href="/event1"', 'href="/event1" rel="sponsored"'), (EN[5][1], "Short note."),
                (EN[5][1], EN[5][0]), ("Estuary", "Coast"), ("<strong>International", "<strong>Buy Tickets for the International"),
                ("<strong>International", "<strong>Register for the International"),
                ("<strong>International", "<strong>Read more about the International"),
                ("<p><a href=\"/event1", "<p class=\"related-news\"><a href=\"/event1")):
            with self.subTest(before=before, after=after):
                for repeated in (True, False):
                    src = page(repeated=repeated)
                    self.assertIn(before, src)
                    self.assertFalse(restored(src.replace(before, after)))

    def test_calendar_validation_does_not_guess_or_accept_impossible_dates(self):
        name = "Field Meeting"

        def check(day, location="İzmir, Türkiye"):
            text = f"{name}: {day} | {location}"
            return event_date(text, len(name.replace(" ", "")) / len(text.replace(" ", "")))

        self.assertEqual(check("29 Şubat 2024"), (2024, 2, 29))
        self.assertEqual(check("March 30-April 2, 2026"), (2026, 3, 30))
        self.assertEqual(check("2-4 Mayıs 2026"), (2026, 5, 2))
        for value in ("29 Şubat 2025", "May 1-July 3, 2026", "30 Mart-1 Şubat 2026",
                      "02/05/2026", "February 30, 2025", "May 1, 0000"):
            self.assertIsNone(check(value))
        self.assertIsNone(check("May 5, 2026", "Register Now"))
        self.assertIsNone(check("2 Mayıs 2026", "Kayıt Ol"))
