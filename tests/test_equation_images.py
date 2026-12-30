"""Exercise image-only scientific notation without external resources."""

from dataclasses import asdict
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from klaryon import filter_document
from klaryon.html import extract_html
from klaryon.notation import MathImageAudit
from klaryon.pipeline import run
from klaryon.preview import build_preview
from klaryon.report import build_report
from klaryon.verify import verify_run


_IMAGE = '<img class="inline-graphic" src="PRIVATE" alt="PRIVATE" title="PRIVATE">'
_INLINE = '<span class="inline-formula">' + _IMAGE + '</span>'
_VALUE = '<math><mfrac><mn>3</mn><mn>4</mn></mfrac></math>'
_PROSE = "The builders calculated the width of the roof before they ordered any of the tiles."


def read(html, **options):
    return filter_document(html, input_format="html", preserve_math=True, **options)


class ImageExpressions(unittest.TestCase):
    def test_count_several_images_and_keep_the_surrounding_prose(self):
        html = f"<p>Distances between 12{_INLINE}34 units need checking against the plot {_INLINE}.</p>"
        regular, = extract_html(html)
        self.assertEqual(regular.math_images, 0)
        self.assertIn("1234", regular.text)
        result = read(html)
        d, = result.decisions
        self.assertIn("12 34", result.text)
        self.assertNotIn("PRIVATE", repr(result))
        self.assertEqual(d.action, "keep")
        self.assertEqual(d.block.math_images, 2)
        self.assertEqual(d.evidence.count("math_image"), 1)
        self.assertEqual(result.standalone_math_images, 0)

    def test_ordinary_pictures_literals_and_hidden_elements_do_not_qualify(self):
        for image in (_IMAGE, '<img alt="equation">', '<span class="equations">' + _IMAGE + '</span>',
                      '<span class="equation"><img class="icon"></span>',
                      '<div hidden>' + _INLINE + '</div>', '<code>' + _INLINE + '</code>',
                      '<pre>' + _INLINE + '</pre>', '<q>' + _INLINE + '</q>',
                      _INLINE.replace("<img", "<img aria-hidden='true'"), "<template>" + _INLINE + "</template>"):
            with self.subTest(image=image):
                result = read(f"<p>{_PROSE}{image}</p>")
                self.assertFalse(result.standalone_math_images)
                self.assertFalse(any(d.block.math_images for d in result.decisions))

    def test_local_mathml_alternative_must_be_visible_and_supported(self):
        def same(*items):
            return '<span role="math">' + "".join(items) + '</span>'
        for pair in (same(_IMAGE, _VALUE), same(_VALUE, _IMAGE)):
            result = read(f"<p>{_PROSE} {pair}</p>")
            self.assertIn("(3)/(4)", result.text)
            self.assertFalse(result.decisions[0].block.math_images)
        for pair in (same(_IMAGE, "<math hidden><mi>x</mi></math>"),
                     same(_IMAGE, "<math><unknown>data</unknown></math>"),
                     _INLINE + _VALUE, same(_IMAGE) + same(_VALUE)):
            d, = read(f"<p>{_PROSE} {pair}</p>").decisions
            self.assertEqual(d.block.math_images, 1)

    def test_independent_images_and_standalone_equation_labels(self):
        image = '<img class="math-image" src="PRIVATE">'
        result = read(f"<div>{image}</div><p>{_INLINE} (12a)</p><p>{_PROSE}</p>")
        self.assertEqual(result.standalone_math_images, 1)
        first, last = result.decisions
        self.assertEqual(first.block.text, "(12a)")
        self.assertEqual(first.reasons, ("math_image_label",))
        self.assertEqual(first.action, "review")
        self.assertEqual(last.block.math_images, 0)
        self.assertEqual(result.text, _PROSE)
        detached = read(image + "<br><br>" + _INLINE)
        self.assertEqual(detached.standalone_math_images, 2)
        self.assertEqual(detached.decisions, ())

    def test_image_in_a_partial_block_keeps_one_warning(self):
        html = f"<p>{_PROSE} Check {_INLINE} here. We was late.</p>"
        d, = read(html, mode="english", review_noise=True).decisions
        self.assertEqual(d.action, "partial")
        self.assertIn("math_image", d.evidence)
        self.assertEqual(d.block.math_images, 1)


class ImageReports(unittest.TestCase):
    def test_audit_counts_are_positive_integers_and_match_signals(self):
        row = {"action": "keep", "signals": ["math_image"], "math_images": 1}
        for change in ({"math_images": True}, {"math_images": 0}, {"math_images": -1},
                       {"math_images": 1.0}, {"signals": []}, {"signals": ["math_image"] * 2}):
            with self.assertRaises(ValueError):
                MathImageAudit().observe([{**row, **change}], 0, True)
        for n in (-1, False, 0.0, None):
            with self.assertRaises(ValueError):
                MathImageAudit().observe([], n, False)
        counts = MathImageAudit()
        self.assertTrue(counts.observe([row], 2, True))
        self.assertEqual(asdict(counts), dict(images=3, standalone=2, blocks=1, documents=1,
                                               retained_blocks=1, written_documents=1))

    def test_worker_replay_preview_and_report_without_attribute_contents(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / "data.jsonl"
            pages = [f"<p>{_PROSE} {_INLINE}</p>"] * 2 + [_INLINE, f"<p>{_INLINE}(1)</p>"]
            path.write_text("".join(json.dumps(dict(id=str(i), html=h)) + "\n"
                                    for i, h in enumerate(pages)), encoding="utf-8")
            out = root / "output"
            summary = run(path, out, preserve_math=True, workers=2, audit_near=True,
                          dedup="near", review_noise=True)
            self.assertEqual(summary["math_images"], dict(images=4, standalone=1, blocks=3,
                             documents=4, retained_blocks=1, written_documents=1))
            self.assertEqual(summary["near_audit"]["by_status"]["math_notation"], 1)
            self.assertEqual(summary["duplicates"], {"exact": 1})
            self.assertTrue(verify_run(out, source=path)["replayed"])
            report = build_report(out, root / "report.html")
            self.assertEqual(report["math_images"], dict(summary["math_images"], inputs=[1, 2, 3, 4]))
            self.assertEqual(report["review_groups"], {"Math notation": 1})
            view = build_preview(path, root / "preview.html", preserve_math=True, hide_text=True)
            self.assertEqual(view["math_images"]["retained_blocks"], 1)
            self.assertNotIn(_PROSE, (root / "preview.html").read_text(encoding="utf-8"))
            self.assertNotIn(_PROSE, (root / "report.html").read_text(encoding="utf-8"))
            for file in (*out.iterdir(), *root.glob("*.html")):
                self.assertNotIn(b"PRIVATE", file.read_bytes())
            default = run(path, root / "default")
            self.assertNotIn("math_images", default)
            self.assertNotIn("math_images", build_report(root / "default", root / "default.html"))
