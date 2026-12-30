"""Review repeated opening material only when a second structure corroborates it."""

import unittest

from klaryon import filter_document
from klaryon.quality import comparison_decisions

HEAD = "Things to see in June"
SUMMARY = "The town has published a new schedule of meetings and concerts for the month of April."
DATES = (
    "The orchestra will open the annual series in the new town hall on Jun 4 at eight in the evening.",
    "One group will perform on the north side of the river on June 14 after a short rehearsal.",
    "The last concert will bring three different bands together on June 25 near the central station.",
)


def calendar(summary=SUMMARY, title=HEAD, stamp="Jun 2, 2026", dates=DATES):
    return (
        f'<article><header><h1>{title}</h1><div class="dek">{summary}</div>'
        f'<p>{stamp}</p></header><p>{summary}</p>'
        + "".join(f"<p>{item}</p>" for item in dates) + "</article>"
    )


def read(raw, **options):
    return filter_document(raw, input_format="html", article_body=True, **options)


def flagged(result):
    return [d for d in result.decisions if "conflicting_month" in d.evidence]


class CalendarTests(unittest.TestCase):
    def test_conflict_is_reviewed_without_editing_dates(self):
        raw = calendar()
        r = read(raw)
        self.assertEqual(r.text, "\n\n".join(DATES))
        issue, = flagged(r)
        self.assertEqual(issue.reasons, ("article_header",))
        self.assertEqual(issue.block.text, SUMMARY)
        self.assertEqual(sum(d.block.text == SUMMARY for d in r.decisions), 2)
        self.assertEqual(comparison_decisions(raw, "html")[2], r.decisions)

    def test_short_repeated_summary_in_a_turkish_calendar(self):
        summary = "İlçemizdeki parklar ve okullarda yeni dönem için hazırlanan etkinlikler nisan ayında."
        dates = (
            "Konser programı 4 Temmuz akşamı saat sekizde belediyenin meydanında düzenlenecek bir etkinlikle başlayacak.",
            "Bu yılki yıllık toplantının 14 Temmuz tarihinde okulun büyük spor salonunda yapılması planlanıyor.",
            "Yaz konserlerinin sonuncusu kent merkezindeki eski tiyatroda 25 Temmuz tarihinde yapılacak.",
        )
        raw = calendar(summary, "Temmuz etkinlik listesi", "2 Temmuz 2026", dates)
        result = read(raw)
        self.assertEqual(result.text, "\n\n".join(dates))
        self.assertEqual(len(flagged(result)), 1)

    def test_ambiguous_dates_and_real_openings_stay(self):
        for raw in (
            calendar(SUMMARY.replace("April", "June")), calendar(title=HEAD.replace("June", "April")),
            calendar(stamp="April 2, 2026"), calendar(stamp="Jun 31, 2026"),
            calendar(stamp="June 2026"), calendar(dates=DATES[:2]),
            calendar(dates=DATES[:2] + (DATES[2].replace("25", "14"),)),
            calendar(dates=DATES[:2] + (DATES[2].replace("June", "April"),)),
            calendar(dates=DATES[:2] + (DATES[2].replace("June", "July"),)),
            calendar(dates=DATES[:2] + (DATES[2].replace("June 25", "Tuesday"),)),
            calendar().replace("April", "May", 1), calendar().replace('class="dek"', ""),
            calendar().replace("</header>", "</header></article><article>"),
            calendar(SUMMARY.replace("new schedule", "schedule of 12 events")),
            calendar(SUMMARY.replace("has published", "has not published")),
        ):
            with self.subTest(raw=raw[:170]):
                self.assertFalse(flagged(read(raw)))


TITLE = "How volunteers monitor the valley streams"
TRAIL = (
    f"<h1>{TITLE}</h1>"
    '<ul><li><a href="/learn">Learn</a></li><li><a href="/guides">Local guides</a></li>'
    f'<li>{TITLE}</li></ul>'
)
CONTENTS = "<h3>Table of Contents</h3>"
PROSE = f"<p>{DATES[0]}</p><h2>In the valley</h2><p>{DATES[1]}</p>"


class TrailTests(unittest.TestCase):
    def test_exact_title_at_the_end_of_a_path(self):
        for index in (CONTENTS, ""):
            raw = f"<body>{TRAIL}{index}{PROSE}</body>"
            r = read(raw)
            group = [d for d in r.decisions if "headline_trail" in d.evidence]
            self.assertEqual(len(group), 2 if index else 1)
            self.assertEqual(group[0].block.text, TITLE)
            self.assertEqual(r.text, read(PROSE).text)
            self.assertEqual(comparison_decisions(raw, "html")[2], r.decisions)

    def test_contact_in_a_label_is_checked_independently_of_masking(self):
        for masking in (True, False):
            r = read(TRAIL.replace("Learn", "help@example.org") + PROSE, mask_contacts=masking)
            self.assertFalse(any("headline_trail" in d.evidence for d in r.decisions))

    def test_ambiguous_labels_and_real_contents_stay(self):
        for raw in (
            TRAIL.replace("monitor", "observe", 1) + PROSE,
            TRAIL.replace("Local guides", "Learn") + PROSE,
            TRAIL.replace('href="/learn"', 'name="learn"') + PROSE,
            TRAIL.replace("h1", "h3") + PROSE,
            TRAIL + CONTENTS + '<ul><li><a href="#june">June</a></li></ul>' + PROSE,
            TRAIL + "<h3>Table of contents design</h3>" + PROSE,
            TRAIL + CONTENTS + PROSE.split("<h2>")[0],
            TRAIL + CONTENTS + "</article><article>" + PROSE,
        ):
            with self.subTest(raw=raw[:180]):
                r = read("<article>" + raw + "</article>")
                self.assertFalse(any("headline_trail" in d.evidence for d in r.decisions))
