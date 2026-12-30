"""Context for repeated labels in otherwise distinct sections of an article."""

from itertools import product
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from klaryon import filter_document
from klaryon.pipeline import run
from klaryon.preview import build_preview
from klaryon.report import build_report
from klaryon.verify import verify_run


INTRO = "A group of volunteers set up a network of small stations across the valley last year."
END = "The final observations became part of the public archive at the end of the project."
LABELS = ("Site description", "Equipment", "Station observations")
TIME = "Recorded from 7 to 11 each morning"
SITE = "The monitoring site is near a small wooded hill."
GEAR = "The volunteers used the same instruments on both sides of the valley."
FIRST = "The river remained near its normal level for the entire day."
NEXT = "Heavy rains caused the nearby stream to rise during the afternoon."
THIRD = "In the evening the water level fell just before sunset."


def section(title, detail, *, labels=LABELS, level=2, time=TIME, site=SITE, gear=GEAR):
    result = f"<h{level}>{title}</h{level}>"
    for label in labels:
        result += f"<h{level+1}>{label}</h{level+1}>"
        if label == LABELS[0]:
            result += f"<p>{site}</p>"
        elif label == LABELS[-1]:
            result += f"<p>{time}</p><p>{detail}</p>"
        else:
            result += f"<p>{gear}</p>"
    return result


def source(*groups, tag="article"):
    return f"<{tag}><p>{INTRO}</p>{''.join(groups)}<p>{END}</p></{tag}>"


def inspect(*groups, tag="article", **opts):
    return filter_document(source(*groups, tag=tag), input_format="html", article_body=True, **opts)


def recovered(result):
    return [d for d in result.decisions if "distinct_section" in d.evidence]


class SectionContextTests(unittest.TestCase):
    def test_preserve_only_the_fields_with_different_retained_content(self):
        for tag, level in product(("main", "article"), (2, 3, 4)):
            with self.subTest(tag=tag, level=level):
                first = section("North", FIRST, level=level)
                second = section("South", NEXT, level=level)
                result = inspect(first, second, tag=tag)
                self.assertEqual(result.text.split("\n\n"), [
                    INTRO, "North", LABELS[0], SITE, LABELS[1], GEAR, LABELS[2], TIME, FIRST,
                    "South", LABELS[2], TIME, NEXT, END,
                ])
                new = recovered(result)
                self.assertEqual([d.block.text for d in new], [LABELS[2], TIME])
                self.assertEqual([d.reasons for d in new], [("section_label",), ("section_value",)])
                self.assertTrue(all(d.action == "keep" and not d.review_spans for d in new))
                self.assertEqual(result.text.count(GEAR), 1)
                with self.assertRaisesRegex(ValueError, "Article body"):
                    inspect(first, second, tag=tag, mode="baseline")
                for opts in ({}, dict(mode="baseline")):
                    basic = filter_document(source(first, second, tag=tag), input_format="html", **opts)
                    self.assertEqual(recovered(basic), [])
                    self.assertLessEqual(basic.text.count(TIME), 1)

    def test_several_consecutive_changes_use_the_original_evidence(self):
        groups = (section("North", FIRST), section("South", NEXT), section("West", THIRD))
        for options in ({}, dict(mode="english", review_noise=True, review_repeats=True, preserve_math=True)):
            result = inspect(*groups, **options)
            self.assertEqual([d.block.text for d in recovered(result)], [LABELS[-1], TIME] * 2)
            for line in (FIRST, NEXT, THIRD):
                self.assertIn("\n\n".join((LABELS[-1], TIME, line)), result.text)

    def test_same_label_and_different_reading_without_repeated_value(self):
        changed = "The station on this side is a short walk from the river."
        result = inspect(section("North", FIRST), section("South", FIRST, site=changed))
        self.assertEqual([d.kept_text for d in recovered(result)], [LABELS[0]])
        self.assertIn(LABELS[0] + "\n\n" + changed, result.text)
        self.assertEqual(result.text.count(TIME), 1)
        self.assertEqual(result.text.count(LABELS[-1]), 1)

    def test_identical_variants_and_cosmetic_changes(self):
        for detail in (FIRST, FIRST.upper(), FIRST[:-1] + "!", "Three new values.", "10 22 24 28 42 54 68"):
            result = inspect(section("North", FIRST), section("South", detail))
            self.assertEqual(recovered(result), [])
        for name in ("North", "North!", "NORTH", "7", "North" * 27):
            self.assertEqual(recovered(inspect(section("North", FIRST), section(name, NEXT))), [])

    def test_no_join_across_containers_or_inconsistent_layouts(self):
        first = section("North", FIRST)
        second = section("South", NEXT)
        for a, b in (
            (first, f"<section>{second}</section>"),
            (f"<section>{first}</section>", f"<section>{second}</section>"),
            (first, "<div><p>Another article follows in its own section.</p></div>" + second),
            (first, section("South", NEXT, level=3)),
            (first, section("South", NEXT, labels=tuple(reversed(LABELS)))),
            (first, second.replace("<h3>", "<h4>").replace("</h3>", "</h4>")),
            (first, second.replace("Equipment", "Instrument list")),
            (first, second.replace("Equipment", "Site description")),
            (first, second.replace("<h3>Equipment", "<h3><button>Equipment</button>")),
            (first, second.replace("Equipment", '<a href="/more">Equipment</a>')),
            (first, second.replace("Equipment", '<input type="text">Equipment')),
            (first, second.replace("<p>" + SITE + "</p>", "")),
        ):
            with self.subTest(markup=b[:90]):
                self.assertEqual(recovered(inspect(a, b)), [])
        for tag in ("div", "aside", "nav", "header", "footer", "form"):
            self.assertEqual(recovered(inspect(first, second, tag=tag)), [])

    def test_copied_field_does_not_gain_credit_for_a_trailing_paragraph(self):
        a = section("North", FIRST)
        b = section("South", FIRST) + "<p>The volunteers distributed their final report online in June.</p>"
        result = inspect(a, b)
        self.assertIn("report online", result.text)
        self.assertEqual(recovered(result), [])

    def test_headings_need_three_to_sixteen_distinct_fields(self):
        for count in (2, 3, 12, 16, 17):
            labels = [LABELS[0], *(f"Reference {i}" for i in range(count - 2)), LABELS[-1]]
            first = section("<strong>North</strong>", FIRST, labels=labels)
            second = section("<em>South</em>", NEXT, labels=labels)
            with self.subTest(count=count):
                self.assertEqual(len(recovered(inspect(first, second))), 2 if 3 <= count <= 16 else 0)

    def test_skip_links_masks_symbols_controls_and_reviewed_text(self):
        first = section("North", FIRST)
        for detail in (
            f'<a href="/x">{NEXT}</a>', "<button>" + NEXT + "</button>",
            "Please send written questions to secretary@example.org for independent verification.",
            "The survey team <code>waited</code> for several days at the station.",
            "The second value was <img role='math'> metres above the old reference point.",
            "They was checking the records again. " + NEXT,
            "Come back for additional news. " * 15, "<em>Unit</em> " + "x" * 1010 + " " + NEXT,
        ):
            with self.subTest(detail=detail[:32]):
                result = inspect(first, section("South", detail), mode="english", review_repeats=True,
                                 review_math_sentences=True)
                self.assertEqual(recovered(result), [])
                self.assertNotIn("secretary@", result.text)

    def test_shared_prose_without_a_short_numeric_pair_stays_deduplicated(self):
        for time in ("Recorded during the morning session", "Recorded at 10 every day of the entire month",
                     "Measurement 7 during spectrophotometrically calibrated environmental monitoring procedures",
                     "The station closes at 17 for all visits."):
            with self.subTest(time=time[:25]):
                result = inspect(section("North", FIRST, time=time), section("South", NEXT, time=time))
                self.assertEqual([d.reasons for d in recovered(result)], [("section_label",)])
                self.assertEqual(result.text.count(time), 1)

    def test_cli_outputs_replay_masks_and_reasons(self):
        html = source(section("North", FIRST), section("South", NEXT))
        with TemporaryDirectory() as folder:
            path = Path(folder)
            data = path / "pages.jsonl"
            data.write_text(json.dumps(dict(id="opaque-station", html=html)) + "\n", encoding="utf-8")
            target = path / "result"
            summary = run(data, target, workers=2, audit_corpus=True, audit_english=True, article_body=True)
            self.assertEqual(summary["reasons"]["section_label"], 1)
            self.assertEqual(summary["reasons"]["section_value"], 1)
            self.assertTrue(verify_run(target, source=data)["replayed"])
            output = json.loads((target / "clean.jsonl").read_bytes())
            self.assertIn("\n\n".join(("South", LABELS[2], TIME, NEXT)), output["text"])
            blocks = json.loads((target / "audit.jsonl").read_bytes())["blocks"]
            changes = [b for b in blocks if "distinct_section" in b["signals"]]
            self.assertEqual([b["reason"] for b in changes], [["section_label"], ["section_value"]])
            self.assertNotIn("outline", repr(blocks))
            self.assertEqual(build_report(target, path / "report.html")["written"], 1)
            preview = path / "inspect.html"
            build_preview(data, preview, hide_text=True, article_body=True)
            page = preview.read_text(encoding="utf-8")
            self.assertIn("section_label", page)
            for term in (TIME, NEXT, FIRST, "opaque-station"):
                self.assertNotIn(term, page)
