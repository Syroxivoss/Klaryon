"""Verify compact table summaries and complete appendices across a resource list."""

import unittest

from klaryon import filter_document
from klaryon.quality import comparison_decisions


TITLE = "<h1>Measuring seasonal change at the estuary</h1>"
SYNOPSIS = (
    "<strong>Summary:</strong>"
    "<p>The field team collected weekly readings along the coast to investigate how water levels vary by season.</p>"
    "<p>The observations reveal why upstream changes alone cannot explain the fluctuations recorded by the "
    "stations near the mouth of the river.</p>"
)
SHARING = '<td><div><a href="/send">Share</a></div></td>'
BODY = (
    "<p>Our team began by surveying the river and checking the location of the original marker on the pier.</p>"
    "<p>The range over the summer was much smaller than the winter readings taken during the first survey.</p>"
    "<p>Because each gauge had been inspected at dawn, we could compare readings from several sites fairly.</p>"
    "<p>The next step was to use those differences to identify locations for a much longer investigation.</p>"
)
SOURCES = (
    '<h2>Related resources</h2><p><a href="/north">Earlier measurements from the north</a></p>'
    '<p><a href="/south">Previous surveys of the southern shore</a></p>'
    '<p><a href="/west">Changes at the western pier</a></p>'
)
LEAD = "<p>The full table shows the average water level at each location.</p>"
LABEL = "<p>Table 2: Average water level</p>"
FOOTER = "<footer>Visit the station website</footer>"


TOPIC = (
    "<p>Station depth readings at the old pier are taken in the morning because the water is usually still.</p>"
    "<p>When the river recedes, the depth at each station has to be checked against our previous measurements.</p>"
) + BODY
REPORTS = (
    '<h2>Further reading</h2><p><a href="/report">Changes in station depth across the northern basin</a></p>'
    '<p><a href="/measure">How local teams calculated the depth at each station</a></p>'
    '<p><a href="/annual">Annual station reports on depth and surface temperature</a></p>'
)

def overview(text=SYNOPSIS, control=SHARING):
    return f"<table><tr><td>{text}</td>{control}</tr></table>"


def line(values):
    return "<tr>" + "".join(f"<td><p>{v}</p></td>" for v in values) + "</tr>"


def grid(size=5):
    cap = '<tr><td colspan="3"><p>Average depth by station</p></td></tr>'
    names = line(("Rank", "Station", "Metres"))
    data = "".join(line((n, f"Station {n}", f"{n}.50")) for n in range(1, size + 1))
    return f"<table><tbody>{cap}{names}{data}</tbody></table>"


def page(*, body=BODY, summary=None, data=None, references=SOURCES, lead=LEAD, caption=LABEL):
    summary = overview() if summary is None else summary
    data = grid() if data is None else data
    return TITLE + summary + body + references + lead + caption + data + FOOTER


def read(source, **options):
    return filter_document(source, input_format="html", article_body=True, **options)


def selected(r, key):
    return [d for d in r.decisions if key in d.evidence]

class TableSummaryTests(unittest.TestCase):
    def test_separate_sharing_cell_is_not_part_of_the_summary(self):
        extras = ("", '<style>.action { color: red }</style><script>unrelated()</script>')
        for extra in extras:
            with self.subTest(extra=extra):
                box = overview(control=SHARING.replace("<div>", "<div>" + extra))
                source = page(summary=box)
                r = read(source)
                kept = selected(r, "table_summary")
                self.assertEqual(len(kept), 3)
                self.assertTrue(r.text.startswith("Summary:"))
                self.assertNotIn("Share", r.text)
                self.assertNotIn("unrelated", r.text)
                self.assertEqual(r.decisions, comparison_decisions(source, "html")[2])
                self.assertFalse(selected(filter_document(source, input_format="html"), "table_summary"))

    def test_a_control_and_optional_byline_can_follow_a_complete_cell(self):
        box = overview(control="") + "<p>By Nehir Kaya</p>"
        r = read(page(summary=box))
        self.assertEqual(len(selected(r, "table_summary")), 3)
        self.assertNotIn("Nehir Kaya", r.text)
        unrelated = overview(control="") + "<p>Breaking news</p>"
        self.assertFalse(selected(read(page(summary=unrelated)), "table_summary"))

    def test_partial_or_cluttered_summaries_do_not_qualify(self):
        for cell in (SYNOPSIS.replace("Summary:", "Special offer"), SYNOPSIS.replace("collected", "buy now"),
                     SYNOPSIS.replace("weekly", "<code>weekly</code>"), SYNOPSIS.replace("season.", "season…"),
                     SYNOPSIS.replace("weekly", '<a href="/more">weekly</a>'),
                     SYNOPSIS.replace("weekly", "weekly for team@example.org"),
                     SYNOPSIS.replace("weekly", "<script>nothing()</script>weekly"),
                     SYNOPSIS.replace("<p>", "<p hidden>", 1)):
            with self.subTest(cell=cell[:70]):
                r = read(page(summary=overview(cell)), mask_contacts=False)
                self.assertFalse(selected(r, "table_summary"))

    def test_ignore_copied_intro_or_an_unverified_story(self):
        first = SYNOPSIS[SYNOPSIS.index("<p>"):SYNOPSIS.index("</p>") + 4]
        for source in (page(body=first + BODY), page().replace(TITLE, ""), page(body="<p>Short.</p>"),
                       page().replace("Share</a>", "Join</a>"), page().replace("</table>", "", 1)):
            self.assertFalse(selected(read(source), "table_summary"))


class RankedAppendixTests(unittest.TestCase):
    def test_complete_grid_preserves_the_order_and_repeated_values(self):
        for tag in ("main", "article", "div"):
            with self.subTest(tag=tag):
                source = f"<{tag}>" + page(data=grid().replace("1.50", "2.50")) + f"</{tag}>"
                result = read(source)
                cells = selected(result, "ranked_table")
                self.assertEqual(len(cells), 21)
                self.assertEqual([d.kept_text for d in cells[3:6]], ["Rank", "Station", "Metres"])
                self.assertEqual([d.kept_text for d in cells[6:12]],
                                 ["1", "Station 1", "2.50", "2", "Station 2", "2.50"])
                self.assertEqual(cells[-1].kept_text, "5.50")
                self.assertEqual(result.decisions, comparison_decisions(source, "html")[2])

    def test_header_width_and_every_cell_are_required(self):
        for fragment in (grid(3), grid().replace('colspan="3"', 'colspan="4"'),
                         grid().replace('colspan="3"', ""), grid().replace("Rank", "Number of visits"),
                         grid().replace("Metres", "Station"), grid().replace("<p>Station 2</p>", ""),
                         grid().replace("<td><p>3.50</p></td>", ""), grid().replace("1.50", "1</p><p>50"),
                         grid().replace("</td>", "", 1),
                         grid().replace("</table>", ""), grid().replace("Station 1", "Station 2")):
            with self.subTest(fragment=fragment[:60]):
                self.assertFalse(selected(read(page(data=fragment)), "ranked_table"))

    def test_a_new_row_can_end_the_previous_row_without_moving_values(self):
        explicit = read(page())
        implied = read(page(data=grid().replace("</tr><tr>", "<tr>")))
        self.assertEqual(len(selected(implied, "ranked_table")), 21)
        self.assertEqual(implied.decisions, explicit.decisions)

    def test_no_reordering_or_inferring_missing_rows(self):
        lead = "<p>The full table shows the depth at all 5 stations in the survey.</p>"
        r = read(page(lead=lead))
        self.assertEqual(len(selected(r, "ranked_table")), 21)
        for malformed in (grid(4), grid(6), grid().replace("<p>4</p>", "<p>3</p>"),
                          grid().replace("<p>2</p>", "<p>9</p>")):
            self.assertFalse(selected(read(page(data=malformed, lead=lead)), "ranked_table"))

    def test_one_protected_cell_prevents_an_incomplete_restore(self):
        for item in ("<a href='/more'>2.50</a>", "<p hidden>2.50</p>", "2.50 per month", "Buy now",
                     "contact@example.org", "<code>2.50</code>", "<input>", "<script>label()</script>2.50"):
            with self.subTest(item=item):
                result = read(page(data=grid().replace("2.50", item)), mask_contacts=False)
                self.assertFalse(selected(result, "ranked_table"))

    def test_turkish_labels_and_decimal_comma(self):
        source = (page().replace("Related resources", "Ek kaynaklar").replace("Rank", "Sıra")
                  .replace("Table 2:", "Tablo 2:").replace(".50", ",50").replace("Summary:", "Özet:"))
        result = read(source)
        self.assertEqual(len(selected(result, "table_summary")), 3)
        self.assertEqual([d.kept_text for d in selected(result, "ranked_table")[8::3]],
                         [f"{n},50" for n in range(1, 6)])

    def test_recovered_paragraphs_still_receive_sentence_review(self):
        lead = LEAD.replace("</p>", " They is ready.</p>")
        source = page(lead=lead)
        self.assertIn("They is ready.", read(source).text)
        r = read(source, mode="english")
        first = selected(r, "ranked_table")[0]
        self.assertEqual(first.action, "partial")
        self.assertEqual(first.kept_text, "The full table shows the average water level at each location.")
        self.assertEqual(first.review_spans[0].rules, ("subject_agreement",))
        self.assertNotIn("They is ready.", r.text)
        self.assertIn("5.50", r.text)

    def test_repeated_sentence_review_keeps_distinct_measurements(self):
        sentence = "We carefully calibrated the instruments before every field observation."
        lead = f"<p>The complete table shows the seasonal measurements at each station. {sentence} {sentence}</p>"
        r = read(page(lead=lead, data=grid().replace("1.50", "2.50")), review_repeats=True)
        self.assertEqual(r.text.count(sentence), 1)
        self.assertEqual(selected(r, "ranked_table")[0].reasons, ("repeat_review",))
        self.assertEqual(r.text.count("2.50"), 2)

    def test_avoid_other_tables_and_new_sections(self):
        for source in (page(caption="<p>Editorial index</p>"), page(lead="<p>More details are available below.</p>"),
                       page(lead="<p>Subscribe for access to the complete table of water levels today.</p>"),
                       page(references=SOURCES.replace("Related resources", "Other sites")),
                       page().replace("<p>Table 2:", "<p><code>Table 2:</code>"),
                       page().replace(LEAD, "<article>" + LEAD).replace(FOOTER, "</article>" + FOOTER)):
            self.assertFalse(selected(read(source), "ranked_table"))

    def test_editorial_titles_must_share_the_caption_and_topic(self):
        source = page(body=TOPIC, references=REPORTS)
        result = read(source)
        self.assertEqual(len(selected(result, "table_resources")), 3)
        self.assertIn("Further reading", result.text)
        self.assertNotIn("/annual", repr(result.decisions))
        self.assertNotIn("unconfirmed_resources", {e for d in result.decisions for e in d.evidence})
        self.assertEqual(result.decisions, comparison_decisions(source, "html")[2])

    def test_resource_links_cannot_validate_themselves(self):
        for refs in (REPORTS.replace("/measure", "/annual"), REPORTS.replace("/annual", "/report?view=2"),
                     REPORTS.replace("Annual", "Sponsored"), REPORTS.replace("Annual", "Buy now"),
                     REPORTS.replace("Changes", "<code>Changes</code>"),
                     REPORTS.replace("Annual", "Free download now"),
                     REPORTS.replace("station reports", "office reports"),
                     REPORTS.replace("Annual", "mail@example.org"),
                     REPORTS.replace('href="/annual"', 'onclick="jump()" href="/annual"')):
            with self.subTest(refs=refs[-88:]):
                result = read(page(body=TOPIC, references=refs), mask_contacts=False)
                self.assertFalse(selected(result, "table_resources"))
                self.assertEqual(len(selected(result, "ranked_table")), 21)
                self.assertNotIn("Further reading", result.text)
                self.assertEqual(selected(result, "unconfirmed_resources")[0].reasons, ("orphan_heading",))
        self.assertFalse(selected(read(page(references=REPORTS)), "table_resources"))
