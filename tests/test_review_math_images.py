"""Screen retained blocks with formula gaps without changing selection of other blocks."""

from dataclasses import replace
import gzip
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from klaryon import Block, filter_blocks, filter_document
from klaryon.pipeline import run
from klaryon.preview import build_preview
from klaryon.report import build_report
from klaryon.review import build_review
from klaryon.verify import verify_run


IMAGE = '<img role="math" src="PRIVATE" alt="PRIVATE">'
VALUE = "<math><mfrac><mn>3</mn><mn>5</mn></mfrac></math>"
BEFORE = "The local team measured the length of the river bed before the spring floods arrived."
AFTER = "The next team repeated the survey every summer and compared the data with the original report."
GAP = f"At noon the level changed by {IMAGE} metres and at three it rose by {IMAGE} metres."
PAGE = f"<article><p>{BEFORE}</p><p>{GAP}</p><p>{AFTER}</p></article>"


def screen(page, **options):
    return filter_document(page, input_format="html", review_math_images=True, **options)


class ReviewMathImages(unittest.TestCase):
    def test_only_affected_text_leaves_output(self):
        prior = filter_document(PAGE, input_format="html", preserve_math=True, article_body=True)
        current = screen(PAGE, article_body=True)
        self.assertEqual(current.text, BEFORE + "\n\n" + AFTER)
        self.assertEqual(current, screen(PAGE, preserve_math=True, article_body=True))
        self.assertEqual(current.decisions[1].block.math_images, 2)
        self.assertEqual(current.decisions[1].evidence.count("math_image"), 1)
        self.assertEqual(prior.decisions[1].action, "keep")
        for old, new in zip(prior.decisions, current.decisions, strict=True):
            wanted = replace(old, action="review", reasons=("math_image_gap",)) if old.block.math_images else old
            self.assertEqual(new, wanted)
        self.assertNotIn("PRIVATE", repr(current))
        self.assertEqual(filter_blocks([Block(BEFORE, math_images=1)], review_math_images=True).text, "")

    def test_visible_mathml_alternatives_and_ordinary_images(self):
        marked = '<img class="inline-graphic" alt="PRIVATE">'
        for v in (marked + VALUE, VALUE + marked):
            html = f'<p>{BEFORE} <span class="inline-formula">{v}</span></p>'
            self.assertEqual(screen(html).text, BEFORE + " (3)/(5)")
        for image in ('<img alt="equation">', '<img class="icon">', f"<code>{IMAGE}</code>",
                      f"<span hidden>{IMAGE}</span>", f"<template>{IMAGE}</template>"):
            self.assertEqual(screen(f"<p>{BEFORE}{image}</p>").text, BEFORE)
        independently = f"<p>{BEFORE} {IMAGE}{VALUE}</p>"
        self.assertEqual(screen(independently).text, "")

    def test_partial_review_becomes_one_whole_masked_block(self):
        html = f"<p>{GAP} Contact field@example.org. We was late.</p>"
        part, = filter_document(html, input_format="html", mode="english", preserve_math=True).decisions
        self.assertEqual(part.action, "partial")
        d, = screen(html, mode="english", review_noise=True, review_repeats=True).decisions
        self.assertEqual((d.action, d.reasons, d.review_spans), ("review", ("math_image_gap",), ()))
        self.assertEqual(d.kept_text, "")
        self.assertNotIn("field@example", d.block.text)
        self.assertIn("[EMAIL]", d.block.text)
        self.assertEqual(d.masks, 1)

    def test_holding_the_only_paragraph_cannot_restore_chrome_or_a_copy(self):
        paragraph = GAP + " A separate team checked the final reading at dusk."
        html = f"<article><h1>A local survey</h1><p>{paragraph}</p><p>{paragraph}</p></article>"
        prior = filter_document(html, input_format="html", article_body=True, preserve_math=True)
        self.assertEqual(prior.decisions[0].action, "review")
        self.assertEqual(prior.decisions[1].reasons, ("prose",))
        result = screen(html, article_body=True)
        self.assertEqual(result.text, "")
        self.assertEqual([d.reasons[0] for d in result.decisions], ["article_title", "math_image_gap", "block_copy"])
        nav = screen(f"<nav>Next {IMAGE}</nav>")
        self.assertEqual(nav.decisions[0].reasons, ("navigation",))

    def test_image_review_does_not_reclassify_a_heading_without_a_prose_anchor(self):
        html = f"<article><h1>A local survey</h1><p>{GAP}</p><p>{GAP}</p></article>"
        prior = filter_document(html, input_format="html", article_body=True, preserve_math=True)
        current = screen(html, article_body=True)
        self.assertEqual(prior.decisions[0], current.decisions[0])
        self.assertEqual(prior.decisions[2], current.decisions[2])
        self.assertEqual(current.decisions[1].reasons, ("math_image_gap",))

    def test_standalone_equations_labels_and_prior_reviews(self):
        page = f"<div>{IMAGE}</div><p>{IMAGE} (11b)</p><p>Value {IMAGE}<math><bogus>x</bogus></math></p>"
        result = screen(page)
        self.assertEqual(result.standalone_math_images, 1)
        self.assertEqual([d.reasons[0] for d in result.decisions], ["math_image_label", "unresolved_math"])
        self.assertEqual(result.text, "")
        body = '<p>We measured <inline-formula><graphic href="PRIVATE"/></inline-formula> units.</p>'
        source = f"<article><body>{body}</body></article>"
        old = filter_document(source, input_format="jats")
        self.assertEqual(old, filter_document(source, input_format="jats", review_math_images=True))
        self.assertEqual(old.decisions[0].reasons, ("unresolved_math",))

    def test_fixed_rules_reject_image_review_and_other_formats_stay_identical(self):
        for call, data in ((screen, PAGE), (filter_blocks, [Block(BEFORE)])):
            opts = {} if call is screen else {"review_math_images": True}
            with self.assertRaisesRegex(ValueError, "combined or english"):
                call(data, mode="baseline", **opts)
        for kind, data in (("text", BEFORE), ("srt", "1\n00:00:00,000 --> 00:00:03,000\n" + BEFORE)):
            self.assertEqual(filter_document(data, input_format=kind),
                             filter_document(data, input_format=kind, review_math_images=True))


class MathImageRuns(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.path = self.root / "figures.jsonl.gz"
        self.dest = self.root / "strict"
        pages = [PAGE, PAGE, IMAGE, f"<p>{IMAGE} (5)</p>", f"<p>{GAP}</p>"]
        with gzip.open(self.path, "wt", encoding="utf-8") as stream:
            for i, html in enumerate(pages):
                print(json.dumps(dict(id=f"item-{i}", html=html)), file=stream)

    def test_worker_replay_and_readers(self):
        summary = run(self.path, self.dest, review_math_images=True, audit_near=True, review_noise=True,
                      workers=2, audit_density=True, review_boilerplate=True)
        self.assertTrue(summary["preserve_math"] and summary["review_math_images"])
        self.assertEqual(summary["math_images"], dict(images=8, standalone=1, documents=5, written_documents=1,
                                                       blocks=4, retained_blocks=0))
        self.assertEqual((summary["written"], summary["duplicates"], summary["empty_after_filter"]),
                         (1, {"exact": 1}, 3))
        self.assertEqual(json.loads((self.dest / "clean.jsonl").read_bytes())["text"], BEFORE + "\n\n" + AFTER)
        self.assertTrue(verify_run(self.dest, source=self.path)["replayed"])
        report = build_report(self.dest, self.root / "summary.html")
        self.assertEqual(report["review_groups"], {"Math notation": 4})
        self.assertEqual(report["math_images"], dict(summary["math_images"], inputs=[1, 2, 3, 4, 5]))
        queue = build_review(self.dest, self.root / "queue.html", reason="math_image_gap", hide_text=True)
        self.assertEqual(queue["matching_rows"], 3)
        preview = build_preview(self.path, self.root / "page.html", review_math_images=True, hide_text=True)
        self.assertTrue(preview["options"]["preserve_math"] and preview["options"]["review_math_images"])
        self.assertEqual(preview["math_images"]["retained_blocks"], 0)
        for page in self.root.glob("*.html"):
            self.assertNotIn("PRIVATE", page.read_text(encoding="utf-8"))
            self.assertNotIn("At noon", page.read_text(encoding="utf-8"))

    def test_malformed_review_settings_do_not_publish(self):
        with self.assertRaises(ValueError):
            run(self.path, self.dest, mode="baseline", review_math_images=True)
        self.assertFalse(self.dest.exists())
        info = run(self.path, self.dest, review_math_images=True)
        del info["preserve_math"]
        (self.dest / "summary.json").write_text(json.dumps(info), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "summary"):
            verify_run(self.dest, source=self.path)
        preview = self.root / "bad.html"
        with self.assertRaises(ValueError):
            build_preview(self.path, preview, mode="baseline", review_math_images=True)
        self.assertFalse(preview.exists())

    def test_cli_filter_and_preview(self):
        cmd = [sys.executable, "-B", "-m", "klaryon"]
        for name in ("filter", "preview"):
            path = self.dest if name == "filter" else self.root / "preview.html"
            out = subprocess.check_output(cmd + [name, self.path, "--out", path, "--review-math-images"])
            data = json.loads(out)
            self.assertTrue(data.get("options", data)["review_math_images"])
            self.assertEqual(data["math_images"]["retained_blocks"], 0)
