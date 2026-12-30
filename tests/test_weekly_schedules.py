"""Weekly schedules inside otherwise ordinary articles."""

import unittest

from klaryon import filter_document
from klaryon.quality import comparison_decisions


INTRO = (
    "The following calendar shows how volunteers will observe the growth of seedlings "
    "at different times of day and compare the groups over several weeks."
)
CLOSING = (
    "After the project ends the local school will publish the measurements with "
    "a description of how each plant was selected."
)
DAYS = {
    "Week": "Monday Tuesday Wednesday Thursday Friday Saturday Sunday",
    "Hafta": "Pazartesi Salı Çarşamba Perşembe Cuma Cumartesi Pazar",
    "Woche": "Montag Dienstag Mittwoch Donnerstag Freitag Samstag Sonntag",
    "Semana": "Lunes Martes Miércoles Jueves Viernes Sábado Domingo",
    "Semaine": "Lundi Mardi Mercredi Jeudi Vendredi Samedi Dimanche",
}
MEASURED = (" ".join(f"Measure leaves for {n} minutes and wait one minute then" for n in range(9, 0, -1))
            + " record the changes in temperature.")


def calendar(weeks=3, language="Week"):
    days = DAYS[language].split()
    rows = []
    for n in range(1, weeks + 1):
        title = f"{n}. Hafta" if language == "Hafta" else f"{language} {n}"
        rows.extend((f"{title}: Seedling observations", f"{days[0]}. Check the glass",
                     f"{days[1]}. Take measurements for {n + 10} minutes", "Record the temperature",
                     f"{days[2]}. Report the changes", f"{days[3]}. Observe for {n + 30} minutes",
                     f"{days[4]}. Check the soil", f"{days[5]}. Replace labels", f"{days[6]}. Rest day"))
    return rows


def article(rows, *, intro=INTRO, before=""):
    items = "".join(f"<li>{row}</li>" for row in rows)
    return (f"<article><h1>Growing seedlings in a glasshouse</h1>{before}<p>{intro}</p>"
            f"<ul>{items}</ul><p>{CLOSING}</p></article>")


def read(source, **options):
    return filter_document(source, input_format="html", article_body=True, **options)


def restored(result):
    return [d for d in result.decisions if "weekly_schedule" in d.evidence]


class ScheduleTests(unittest.TestCase):
    def test_distinct_weeks_keep_their_own_steps_in_order(self):
        for language in DAYS:
            with self.subTest(language=language):
                rows = calendar(language=language)
                source = article(rows)
                result = read(source)
                self.assertEqual(result.text, "\n\n".join([INTRO, *rows, CLOSING]))
                self.assertEqual(len(restored(result)), 12)
                self.assertTrue(all(x.action == "keep" and x.reasons == ("schedule_item",)
                                    for x in restored(result)))
                self.assertEqual(result.decisions, comparison_decisions(source, "html")[2])
                self.assertEqual(result.text, read(source, review_repeats=True).text)
                self.assertEqual(result.text, read(source, mode="english").text)

    def test_general_filter_still_removes_duplicate_items(self):
        source = article(calendar())
        result = filter_document(source, input_format="html")
        self.assertFalse(restored(result))
        self.assertEqual(result.text.count("Record the temperature"), 1)
        self.assertEqual(read(source).text.count("Record the temperature"), 3)

    def test_changing_measurements_inside_one_instruction(self):
        rows = calendar()
        rows.insert(5, MEASURED)
        source = article(rows)
        result = read(source, review_repeats=True)
        self.assertEqual(result.text, "\n\n".join([INTRO, *rows, CLOSING]))
        step = next(d for d in result.decisions if d.block.text == MEASURED)
        self.assertEqual(step.action, "keep")
        self.assertEqual(step.evidence, ("repetitive", "weekly_schedule"))

    def test_an_unchanging_or_looping_instruction_stays_in_review(self):
        for sequence in ([4] * 12, [4, 3, 2, 1] * 3):
            rows = calendar()
            rows.insert(4, " ".join(f"Measure leaves for {n} minutes and wait one minute then"
                                    for n in sequence) + " record the changes in temperature.")
            result = read(article(rows))
            self.assertNotIn(rows[4], result.text)
            self.assertFalse(restored(result))

    def test_complete_schedule_in_one_language_required(self):
        original = article(calendar())
        for old, new in (("Week 1", "Week 2"), ("Week 3", "Week 4"), ("Week 2", "Hafta 2"),
                         ("Wednesday.", "Thursday."), ("Monday.", "Tuesday."),
                         ("<li>Sunday. Rest day</li>", ""), ("Thursday.", "Perşembe.")):
            with self.subTest(new=new):
                self.assertFalse(restored(read(original.replace(old, new, 1))))
        self.assertFalse(restored(read(article(calendar(2)))))
        self.assertFalse(restored(read(article(calendar(), intro="Read the calendar."))))

    def test_two_distinct_days_need_independent_measurements(self):
        source = article(calendar())
        for old, new in (("for 12 minutes", "for 11 minutes"), ("32 minutes", "32 plants"),
                         ("minutes", "entries")):
            with self.subTest(old=old):
                self.assertFalse(restored(read(source.replace(old, new))))
        repeated = source.replace("for 13 minutes", "for 11 minutes").replace("for 33 minutes", "for 31 minutes")
        self.assertFalse(restored(read(repeated)))

    def test_no_unrelated_copy_or_adjacent_duplicate(self):
        items = calendar()
        prior = "<ul><li>Record the temperature</li></ul>"
        self.assertFalse(restored(read(article(items, before=prior))))
        items.insert(3, items[3])
        self.assertFalse(restored(read(article(items))))

    def test_reject_mixed_lists_and_untrusted_content(self):
        source = article(calendar(4))
        for extra in ('<a href="/visit">New details</a>', "<code>count += 1</code>", "info@example.org",
                      "https://example.org/report", "Price $20", "<button>Open schedule</button>"):
            with self.subTest(extra=extra):
                modified = source.replace("Tuesday.", f"Tuesday. {extra}", 1)
                for mask in (True, False):
                    self.assertFalse(restored(read(modified, mask_contacts=mask)))
