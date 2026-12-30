"""Synthetic scientific notation and ordinary HTML that should remain ordinary."""

from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from klaryon import filter_document
from klaryon.cli import main
from klaryon.html import extract_html
from klaryon.pipeline import run
from klaryon.preview import build_preview
from klaryon.report import build_report
from klaryon.verify import verify_run
from tests.test_dedup import ARTICLE, TYPO


_FRAC = "<mfrac><mn>1</mn><mn>2</mn></mfrac>"
_NOTE = "<math><semantics>" + _FRAC + "<annotation>PRIVATE</annotation></semantics></math>"
_BAD = "<math><mfrac><mn>1</mn></mfrac></math>"
_TAIL = "A separate observation follows in the next paragraph."


def _read(html, **opts):
    return filter_document(html, input_format="html", preserve_math=True, **opts)


class MathNotationTests(unittest.TestCase):
    def test_preserve_grouping_and_exclude_secondary_representations(self):
        cases = (
            (_FRAC, "(1)/(2)"),
            (f"<msqrt>{_FRAC}</msqrt>", "sqrt((1)/(2))"),
            ("<mroot><mn>27</mn><mn>3</mn></mroot>", "root(3, 27)"),
            ("<msubsup><mi>x</mi><mi>i</mi><mn>2</mn></msubsup>", "x_(i)^(2)"),
            ("<msub><mi>k</mi><mn>1</mn></msub>", "k_(1)"),
            ("<msup><mrow><mi>x</mi><mo>+</mo><mi>y</mi></mrow><mn>2</mn></msup>", "(x + y)^(2)"),
            ("<mstyle><mn>2</mn><mspace/><mo>&#x2062;</mo><mi>θ</mi></mstyle>", "2 × θ"),
            ("<mi>r</mi><mo>=</mo><mfrac><mn>15</mn><mn>100</mn></mfrac>", "r = (15)/(100)"),
        )
        for raw, expected in cases:
            with self.subTest(raw=raw):
                html = f"<math alttext='PRIVATE'><semantics><mrow>{raw}</mrow>" \
                       "<annotation-xml><div><math><mi>SECRET</mi></math></div></annotation-xml>" \
                       "<annotation encoding='application/x-tex'>PRIVATE</annotation></semantics></math>"
                doc = _read(html, mode="english", review_noise=True, review_repeats=True)
                self.assertEqual(doc.text, expected)
                self.assertEqual(doc.decisions[0].reasons, ("math_expression",))
                self.assertEqual(doc.decisions[0].block.literal_spans, ((0, len(expected)),))
                self.assertIn("mathml", doc.decisions[0].evidence)
                self.assertNotIn("PRIVATE", str(doc))
                self.assertNotIn("SECRET", str(doc))

    def test_keep_context_and_boundaries_around_adjacent_expressions(self):
        html = f"<p>We counted 2<math><mi>x</mi></math>{_NOTE}of the combined observations.</p>"
        self.assertEqual(_read(html).text, "We counted 2 x (1)/(2) of the combined observations.")
        formula = f"<math>{_FRAC}</math>"
        self.assertEqual(extract_html(formula)[0].text, "12")
        self.assertEqual(extract_html(formula, preserve_math=True)[0].text, "(1)/(2)")
        self.assertEqual(_read(f"<article><p>See {formula}.</p></article>").text, "See (1)/(2).")

    def test_numeric_scripts_and_conservative_guards(self):
        for src, expected in (
            ("10<sup>−3</sup>", "10^(−3)"), ("20m<sup>2</sup>", "20m^(2)"),
            ("H<sub>2</sub>SO<sub>4</sub>", "H_(2)SO_(4)"),
            ("x<sub>1</sub><sup>2</sup>", "x_(1)^(2)"),
            ("CO<sub>2</sub>", "CO_(2)"), ("<i>F</i><sub>1</sub>", "F_(1)"),
            ("<em>x</em><sub><i>i</i></sub>", "x_(i)"),
            ("<em>A</em><sub><em>B</em>2<em>C</em></sub>", "A_(B2C)"),
        ):
            with self.subTest(src=src):
                self.assertEqual(_read(f"<article><p>Here {src} is one value.</p></article>").text,
                                 f"Here {expected} is one value.")
        for src in (
            "in 2025<sup>3</sup>", "note<sup>3</sup>", "wor<i>d</i><sup>2</sup>",
            "21<sup>st</sup>", "m <sup>3</sup>", "A<sup><a href='#n'>2</a></sup>",
            "s<sup id='note'>4</sup>", "<a href='#'>F<sub>1</sub></a>",
            "x<sup>1, 2</sup>", "x<sup><b>2</b></sup>", "x<sup hidden>2</sup>",
            "x<sub><i hidden>n</i></sub>", "A<sub>word</sub>", "B<sup>a</sup>",
            "footnote<sub>y</sub>", "x<sub>AA<em style='display:none'>4</em></sub>",
            "<pre>10<sup>3</sup></pre>", "<code>10<sup>3</sup></code>",
        ):
            with self.subTest(src=src):
                self.assertEqual(extract_html(src), extract_html(src, preserve_math=True))

    def test_unknown_and_malformed_expressions_go_to_review_with_their_context(self):
        for expr in (
            _BAD, "<math><msup><mi>x</mi></msup></math>", "<math><mover><mi>x</mi></mover></math>",
            "<math><mfrac linethickness='0'><mn>1</mn><mn>2</mn></mfrac></math>",
            "<math><mi>x</mi><annotation>PRIVATE</math>", "<math><mrow><mn>17</mn></math>",
            "<math><mi>r</mi><mphantom>PRIVATE</mphantom><mtable></mtable></math>",
            "<math><mfrac><mn>1</mn>", "<math><semantics><mi>x</mi><mi>y</mi></semantics></math>",
            "<math><mi hidden>PRIVATE</mi></math>", "<math><mn>" + "2" * 33000 + "</mn></math>",
            "<math>" + "<msqrt>" * 75 + "<mi>x</mi>" + "</msqrt>" * 75 + "</math>",
            "<math>" + "<mi>x</mi>" * 2100 + "</math>",
        ):
            with self.subTest(expr=expr[:80]):
                html = f"<article><p>Check this estimate of {expr} before publication.</p><p>{_TAIL}</p></article>"
                doc = _read(html, review_repeats=True, review_noise=True)
                self.assertEqual(doc.text, _TAIL)
                self.assertEqual(doc.decisions[0].action, "review")
                self.assertEqual(doc.decisions[0].reasons, ("unresolved_math",))
                self.assertNotIn("PRIVATE", str(doc))
        lone = _read("<p>Check this estimate of <math><mn>10</mn>")
        self.assertEqual(lone.decisions[0].action, "review")
        self.assertIn("10", lone.decisions[0].block.text)

    def test_hidden_content_cannot_join_the_expression_or_the_fallback(self):
        hidden = ("<mi style='display:none'>PRIVATE</mi><mi hidden>PRIVATE</mi>"
                  "<mi aria-hidden='true'>PRIVATE</mi><mphantom>PRIVATE</mphantom>"
                  "<script>PRIVATE</script><style>PRIVATE</style>"
                  "<annotation-xml><p><math><mi>PRIVATE</mi></math></p></annotation-xml>")
        for last in ("", "<unknown/>"):
            result = _read(f"<math><mn>73</mn>{hidden}{last}</math>")
            self.assertNotIn("PRIVATE", str(result))
            self.assertEqual(result.decisions[0].block.text, "73")
            self.assertEqual(result.text, "" if last else "73")
        self.assertEqual(_read(f"<nav>{_NOTE}</nav><p hidden>{_NOTE}</p><p>{_TAIL}</p>").text, _TAIL)

    def test_offsets_after_contact_masking_and_literal_protection(self):
        formula = "<math><mtext>She go home.</mtext></math>"
        html = f"<p>Ask desk@example.org about {formula} for another example. We was late.</p>"
        doc = _read(html, mode="english")
        d, = doc.decisions
        self.assertEqual(d.action, "partial")
        self.assertEqual(d.masks, 1)
        i, j = d.block.literal_spans[0]
        self.assertEqual(d.block.text[i:j], "She go home.")
        self.assertEqual(doc.text, "Ask [EMAIL] about She go home. for another example.")
        self.assertEqual(len(d.review_spans), 1)


class MathRunTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.path = self.root / "examples.jsonl"
        self.out = self.root / "results"

    def write(self, rows):
        self.path.write_text("".join(json.dumps({"id": str(i), "html": html}) + "\n"
                                     for i, html in enumerate(rows)), encoding="utf-8")

    def test_preserved_notation_bypasses_near_matching_and_exact_copies_still_match(self):
        self.write([f"<p>{text} The ratio is {_NOTE}.</p>" for text in (ARTICLE, TYPO, ARTICLE)])
        stats = run(self.path, self.out, preserve_math=True, dedup="near", audit_near=True)
        self.assertEqual(stats["duplicates"], {"exact": 1})
        self.assertEqual(stats["near_audit"]["by_status"], {"math_notation": 2, "exact": 1})
        self.assertTrue(verify_run(self.out, source=self.path)["replayed"])

    def test_excluded_equations_do_not_disable_matching(self):
        self.write([f"<p>{text}</p><p>Incomplete {_BAD}.</p>" for text in (ARTICLE, TYPO)])
        stats = run(self.path, self.out, preserve_math=True, dedup="near", audit_near=True)
        self.assertEqual(stats["duplicates"], {"near": 1})
        self.assertEqual(stats["near_audit"]["by_status"], {"eligible": 2})

    def test_end_to_end_report_and_preview_compatibility(self):
        self.write([f"<p>Read {_NOTE} as the first fraction. We was late.</p>"
                    f"<p>Another equation {_BAD} needs the original.</p>"])
        output = StringIO()
        with redirect_stdout(output):
            self.assertEqual(main(["filter", str(self.path), "--out", str(self.out), "--preserve-math",
                                   "--audit-english", "--article-body", "--workers", "2"]), 0)
        stats = json.loads(output.getvalue())
        self.assertTrue(stats["preserve_math"])
        self.assertEqual(stats["english_audit"]["sentences"], 1)
        self.assertTrue(verify_run(self.out, source=self.path)["replayed"])
        review = json.loads((self.out / "review.jsonl").read_bytes())
        self.assertEqual(review["reason"], ["unresolved_math"])
        self.assertIn("Another equation", review["text"])
        report = build_report(self.out, self.root / "report.html")
        self.assertEqual(report["review_groups"], {"Math notation": 1})
        page = self.root / "preview.html"
        view = build_preview(self.path, page, preserve_math=True, audit_english=True, article_body=True)
        self.assertEqual(view["english_audit"], stats["english_audit"])
        self.assertTrue(view["options"]["preserve_math"])
        payload = page.read_text(encoding="utf-8")
        self.assertNotIn("PRIVATE", payload)
        self.assertIn("(1)/(2)", payload)

    def test_plain_text_unchanged_and_baseline_rejected(self):
        text = "We printed the expression <math>1/3</math> as plain text."
        self.assertEqual(filter_document(text), filter_document(text, preserve_math=True))
        self.write([_NOTE])
        with redirect_stderr(StringIO()) as err:
            self.assertEqual(main(["filter", str(self.path), "--mode", "baseline",
                                   "--out", str(self.out), "--preserve-math"]), 1)
        self.assertIn("Math notation", err.getvalue())
        self.assertFalse(self.out.exists())
        with self.assertRaises(ValueError):
            _read(_NOTE, mode="baseline")
