"""Check field lists after detached tables and numbered galleries."""
import unittest

from klaryon import filter_document
from klaryon.quality import comparison_decisions


PROSE = (
    "<p>The station recorded a drop in the river level over the last two weeks of the winter.</p>"
    "<p>After the second storm the team checked the readings on foot before sending the report.</p>"
)
TABLE = "<p>Average values</p><table><tr><td>East</td><td>7.5</td></tr></table>"
HEAD = "<h3>Station readings</h3>"
SLIDES = "".join(
    f"<figure><button>{i} / 3</button></figure><h3>Station section {i}</h3>"
    f"<p>For section {i} the reading was confirmed by a separate technician when the river fell.</p>"
    for i in (1, 2)
) + "<figure><button>3 / 3</button></figure>"


def records(labels=range(2008, 2016), sep=":"):
    items = "".join(f"<li>{label}{sep} no signal at station {i}</li>" for i, label in enumerate(labels))
    return f"<ul>{items}</ul>"


def check(tail, **options):
    return filter_document(f"<article>{PROSE}{tail}</article>", input_format="html", article_body=True, **options)


def kept(result):
    return [d.block.text for d in result.decisions if "closing_fields" in d.evidence]


def counts(result):
    return [d.block.text for d in result.decisions if d.reasons == ("slide_number",)]


class FieldListTests(unittest.TestCase):
    def test_years_in_both_directions(self):
        for step in (1, -1):
            result = check(TABLE + HEAD + records(range(2008, 2016)[::step]))
            self.assertEqual(len(kept(result)), 9)
            self.assertEqual(kept(result)[1], f"{2008 if step == 1 else 2015}: no signal at station 0")
            self.assertIn("2012: no signal", result.text)
            self.assertNotIn("Average values", kept(result))

    def test_named_fields_after_last_counter(self):
        keys = ["Depth", "Length", "Width", "Weight", "Pressure", "Temperature"]
        tail = SLIDES + HEAD + records(keys, "：")
        result = check(tail)
        self.assertEqual(kept(result)[-1], "Temperature： no signal at station 5")
        self.assertEqual(counts(result)[:2], ["1 / 3", "2 / 3"])
        self.assertNotIn(" / 3", result.text)
        raw = f"<article>{PROSE}{tail}</article>"
        self.assertEqual(result.decisions, comparison_decisions(raw, "html")[2])
        plain = filter_document(raw, input_format="html")
        self.assertFalse(kept(plain) or counts(plain))

    def test_no_extension_for_an_incomplete_or_unrelated_record(self):
        for rows in [records(range(2000, 2005)), records().replace("2010:", "2008:"),
                     records().replace("2010:", "2020:"), records().replace("2010:", "Height:"),
                     records().replace("2013:", "2013"), records(range(1, 9)),
                     records().replace("station 2", "<a href='/station'>Station 2</a>"),
                     records().replace("station 2", "call us at team@example.org"),
                     records().replace("station 2", "Subscribe to our newsletter"),
                     records().replace("station 1", "<button>Enter</button>")]:
            for mask in (True, False):
                self.assertFalse(kept(check(TABLE + HEAD + rows, mask_contacts=mask)))

    def test_scope_and_table_guards(self):
        for gap in ["<p>Miscellaneous</p>", TABLE.replace("East", "<a href='/item'>East</a>"),
                    "<aside>" + TABLE + "</aside>", TABLE + "<p>Other notes</p>"]:
            self.assertFalse(kept(check(gap + HEAD + records())))
        self.assertFalse(kept(check(TABLE + "<article>" + HEAD + records() + "</article>")))
        self.assertFalse(kept(check(HEAD + PROSE + TABLE + HEAD + records())))

    def test_interrupted_or_inconsistent_slides_are_not_counters(self):
        for gallery in [SLIDES.replace("3 / 3", "1 / 3"), SLIDES.replace("1 / 3", "1 / 5"),
                        SLIDES.replace(" / 3", " / 3 mg"), SLIDES.replace("button", "div"),
                        SLIDES.replace("figure", "div"), SLIDES.replace("h3", "p"),
                        SLIDES.replace("2 / 3", "2 / 3<aside>More</aside>")]:
            self.assertFalse(counts(check(gallery + HEAD + records())))
        self.assertIn("2 / 3", check(SLIDES.replace("button", "div") + HEAD + records()).text)
