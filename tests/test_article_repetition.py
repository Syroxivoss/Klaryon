"""Structured repetition can carry information inside an established article."""

from __future__ import annotations

import unittest

from klaryon import filter_document
from klaryon.quality import comparison_decisions


LEFT = "<p>The harbor team inspected the old boats before the fishermen returned to the village.</p>"
RIGHT = "<p>Another group studied the records kept by the dock manager for the previous season.</p>"
DETAIL = "<p>The annual report identifies several reasons why the construction took longer than planned.</p>"
MORE = "<p>Several families in the area shared photographs showing the old bridge before the recent work.</p>"
PROSE = (
    "After a looooooong walk through narrow streets beside the new harbor, we finally reached "
    "the eastern gates just as the final few vendors were closing their stalls."
)
DIAGRAM = (
    "┌─────────────────────────────────┐ "
    "│ First step Collect the readings from six instruments at the north gate │ "
    "│ Next step Check the weather records for changes in humidity at noon │ "
    "└─────────────────────────────────┘"
)
LABELS = ("First group", "Second group", "Final group")
VALUES = (("Yes",) * 6, ("No", "Yes", "No", "Yes", "No", "Yes"), ("Yes",) * 6)


def grid(values=VALUES, labels=LABELS, choices="Yes/No", *, split=True):
    width = len(values[0])
    header = f"<tr><th>Options ({choices})</th>" + "".join(f"<th>Class {j}</th>" for j in range(width)) + "</tr>"
    body = []
    for label, row in zip(labels, values, strict=True):
        field = f"<p>{label}</p>" if split else label
        cells = "".join(f"<td>{value}</td>" for value in row)
        body.append(f"<tr><td>{field}</td>{cells}</tr>")
    return "<table><thead>" + header + "</thead><tbody>" + "".join(body) + "</tbody></table>"


def page(body, wrap="article"):
    return f"<{wrap}>{LEFT}{body}{RIGHT}{DETAIL}</{wrap}>"


def evaluate(source, **opts):
    return filter_document(source, input_format="html", article_body=True, **opts)


def tagged(report, role):
    return [d for d in report.decisions if d.reasons == (role,)]


ITEMS = (
    "We measured the length of the pier at low tide to check the measurements from last season.",
    "We compared the notes with the photographs held by families on the western shore of the island.",
)
GAP = "<ul>" + "".join(f'<li><a href="/index/{i}">Index {i}</a></li>' for i in range(12)) + "</ul>"


def interrupted(items=ITEMS):
    details = "<ul>" + "".join(f"<li>{t}</li>" for t in items) + "</ul>"
    return (f"<article>{LEFT}{RIGHT}{details}<h2>Crossing the water</h2>{GAP}"
            f"{DETAIL}{MORE}{LEFT.replace('harbor', 'local')}{RIGHT.replace('Another', 'The next')}</article>")


class ArticleRepetition(unittest.TestCase):
    def test_duplicate_cell_sequences_with_distinct_labels(self):
        source = page(grid())
        result = evaluate(source)
        self.assertEqual(result.text.count("Yes Yes Yes Yes Yes Yes"), 2)
        self.assertEqual(len(tagged(result, "table_rating")), 2)
        self.assertEqual(result.decisions, comparison_decisions(source, "html")[2])
        self.assertNotIn("Yes Yes Yes Yes Yes Yes", filter_document(source, input_format="html").text)
        self.assertEqual(evaluate(source, review_repeats=True).text, result.text)

    def test_rating_choices_need_consistent_rows(self):
        for table in (
            grid(choices="Open/Closed"), grid(choices="Yes/Yes"),
            grid(labels=("Repeated", "Second group", "Repeated")), grid(values=[VALUES[0]] * 3),
            grid().replace("Yes</td>", "Maybe</td>", 1), grid().replace("<td>Yes</td>", "", 1),
            grid().replace("<td>Yes", "<td colspan='2'>Yes", 1),
            grid().replace("<td>Yes", "<td hidden>Yes", 1),
            grid().replace("First group", "<code>First group</code>"),
            grid().replace("First group", '<a href="/one">First group</a>'),
            grid().replace("First group", "data@example.org"),
            grid().replace("First group", "<button>First group</button>"),
            grid().replace("First group", "First group Yes").replace("<td>Yes</td>", "<td></td>", 1),
        ):
            with self.subTest(table=table[:140]):
                self.assertFalse(tagged(evaluate(page(table)), "table_rating"))
        self.assertFalse(tagged(evaluate("<article>" + grid() + "</article>"), "table_rating"))

    def test_one_extended_letter_inside_a_word(self):
        source = page(f"<p>{PROSE}</p>")
        for opts in ({}, {"mode": "english"}, {"review_repeats": True}):
            self.assertEqual(tagged(evaluate(source, **opts), "extended_letter")[0].kept_text, PROSE)
        for change in ("loooooooooooooooooong", "looooooong rooooooooad", "-------", "aaaaaaa"):
            altered = source.replace("looooooong", change)
            self.assertFalse(tagged(evaluate(altered), "extended_letter"))
        self.assertFalse(tagged(evaluate(source.replace("article>", "div>")), "extended_letter"))

    def test_box_drawing_requires_prose_on_both_sides(self):
        source = page(f"<p>{DIAGRAM}</p>")
        self.assertEqual(tagged(evaluate(source), "text_diagram")[0].kept_text, DIAGRAM)
        for variant in (source.replace("┘", ""), source.replace("First", "!!!!!!!!!"),
                        source.replace(LEFT, ""), source.replace("humidity", "team@example.org")):
            self.assertFalse(tagged(evaluate(variant), "text_diagram"))

    def test_full_list_sentences_across_a_link_gap(self):
        result = evaluate(interrupted())
        for item in ITEMS:
            self.assertIn(item, result.text)
        self.assertEqual(sum("article_list_context" in d.evidence for d in result.decisions), 2)
        self.assertNotIn("Index 1", result.text)
        for bad in (ITEMS[:1], (ITEMS[0], ITEMS[0]), (ITEMS[0], "Weekly payments"),
                    (ITEMS[0], ITEMS[1].replace("notes", "desk@example.org")),
                    (ITEMS[0], ITEMS[1].replace("notes", "<code>notes</code>"))):
            self.assertFalse(any("article_list_context" in d.evidence for d in evaluate(interrupted(bad)).decisions))
