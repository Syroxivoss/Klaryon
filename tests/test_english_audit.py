"""Check retained English sentence warnings without using real records."""

from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from klaryon import filter_document
from klaryon.cli import main
from klaryon.integrity import OUTPUTS, file_info, manifest
from klaryon.pipeline import run
from klaryon.preview import build_preview
from klaryon.report import build_report
from klaryon.verify import verify_run


_HTML = (
    "<article><h1>Light 💡</h1>"
    "<p>Call peter@example.org about our report. She have a apple. "
    "We planted a apple tree in our garden. We planted a apple tree in our garden. "
    "We is here now.</p><p>She said <q>He go home.</q> "
    "The code <code>She go home.</code> is a sample.</p></article>"
)


class EnglishAuditTests(unittest.TestCase):
    def setUp(self):
        scratch = TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        self.source = self.root / "input.jsonl"
        self.folder = self.root / "audit"
        self.page = self.root / "report.html"
        self.write([{"html": "<script>She go home.</script>"}, {"html": _HTML}, {"html": _HTML},
                    {"text": "She have a long journey ahead of her today."}])

    def write(self, records):
        self.source.write_text("".join(json.dumps({"id": f"secret-{i}", **r}) + "\n"
                                       for i, r in enumerate(records)), encoding="utf-8")

    def rows(self, name="audit.jsonl"):
        return [json.loads(line) for line in (self.folder / name).read_bytes().splitlines()]

    def test_exact_output_and_replay_for_partly_kept_html(self):
        base = self.root / "ordinary"
        plain = run(self.source, base, review_repeats=True, audit_corpus=True)
        self.assertNotIn("english_audit", plain)
        result = run(self.source, self.folder, review_repeats=True, audit_corpus=True,
                     audit_english=True, workers=2)
        for name in ("clean.jsonl", "review.jsonl"):
            self.assertEqual((base / name).read_bytes(), (self.folder / name).read_bytes())
        self.assertTrue(verify_run(self.folder, source=self.source)["replayed"])
        self.assertEqual(result["english_audit"], {
            "documents": 1, "documents_with_warnings": 1, "paragraphs": 2,
            "partial_paragraphs": 1, "paragraphs_with_warnings": 1,
            "sentences": 3, "characters": 70, "by_rule": {"subject_agreement": 2, "article_sound": 2},
        })
        empty, kept, duplicate, reviewed = self.rows()
        self.assertTrue(duplicate["duplicate"])
        self.assertFalse(reviewed["written"])
        self.assertNotIn("english_warnings", str((empty, duplicate, reviewed)))
        self.assertNotIn("apple", str(kept))
        blocks = kept["blocks"]
        self.assertNotIn("english_warnings", blocks[0])
        self.assertNotIn("english_warnings", blocks[2])
        warnings = blocks[1]["english_warnings"]
        self.assertEqual(warnings[0]["rules"], ["subject_agreement", "article_sound"])
        self.assertEqual(len(blocks[1]["review_spans"]), 1)
        clean = self.rows("clean.jsonl")[0]["text"]
        source = filter_document(_HTML, input_format="html", review_repeats=True)
        for s, expected in zip(warnings, ("She have a apple.", "We planted a apple tree in our garden.",
                                          "We is here now."), strict=True):
            self.assertEqual(source.decisions[1].block.text[s["start"]:s["end"]], expected)
            self.assertEqual(clean[s["clean_start"]:s["clean_end"]], expected)
        self.assertIn("[EMAIL]", clean)

    def test_cli_preview_and_report_disclose_no_text(self):
        output = StringIO()
        with redirect_stdout(output):
            self.assertEqual(main(["filter", str(self.source), "--out", str(self.folder),
                                   "--audit-english", "--review-repeats"]), 0)
        stats = json.loads(output.getvalue())["english_audit"]
        hidden = self.root / "hidden.html"
        with redirect_stdout(StringIO()):
            self.assertEqual(main(["preview", str(self.source), "--record", "2", "--out", str(hidden),
                                   "--hide-text", "--audit-english", "--review-repeats"]), 0)
        page = hidden.read_text(encoding="utf-8")
        payload = json.loads(page.split('id="data">')[1].split("</script>")[0])
        self.assertEqual(payload["totals"]["english_audit"], stats)
        self.assertEqual(payload["totals"]["reviewed_sentences"], 1)
        self.assertEqual(payload["rows"][1]["english_warnings"],
                         self.rows()[1]["blocks"][1]["english_warnings"])
        overview = build_report(self.folder, self.page)
        self.assertEqual(overview["english_audit"]["inputs"], [2])
        self.assertEqual(overview["english_audit"]["sentences"], 3)
        self.assertEqual(overview["choices"]["rows"], 3)
        report = self.page.read_text(encoding="utf-8")
        self.assertIn("English warnings in clean text", report)
        self.assertNotIn("article_sound", report + str(overview))
        for term in ("peter@", "secret-", "apple", "She go", "Light 💡", "💡"):
            self.assertNotIn(term, page + report + str(overview))

    def test_zero_warnings_and_empty_prose(self):
        self.write([{"html": "<script>She go home.</script>"}])
        stats = run(self.source, self.folder, audit_english=True)["english_audit"]
        self.assertFalse(any(stats.values()))
        view = build_preview(self.source, self.root / "empty.html", audit_english=True)
        self.assertEqual(view["english_audit"], stats)
        self.assertEqual(build_report(self.folder, self.page)["english_audit"]["inputs"], [])

    def test_baseline_allows_diagnostics_and_caps_examples(self):
        self.write([{"text": "Our team kept the whole report. She go home."}] * 8)
        stats = run(self.source, self.folder, mode="baseline", dedup="none", audit_english=True)
        self.assertEqual(stats["english_audit"]["sentences"], 8)
        self.assertEqual(self.rows("review.jsonl"), [])
        self.assertEqual(build_report(self.folder, self.page)["english_audit"]["inputs"], list(range(1, 7)))

    def test_reject_english_review_with_audit_before_creating_output(self):
        for cmd in ("filter", "preview"):
            with self.subTest(cmd=cmd), redirect_stderr(StringIO()) as error:
                self.assertEqual(main([cmd, str(self.source), "--mode", "english",
                                       "--audit-english", "--out", str(self.page)]), 1)
                self.assertIn("either --audit-english or --mode english", error.getvalue())
                self.assertFalse(self.page.exists())

    def test_report_rejects_misaligned_or_double_counted_warnings(self):
        original = run(self.source, self.folder, review_repeats=True, audit_english=True)
        rows = self.rows()
        for key in ("outside", "gap", "reused", "totals", "missing", "duplicate", "bad_rule", "bool"):
            with self.subTest(key=key):
                data = json.loads(json.dumps(rows))
                summary = json.loads(json.dumps(original))
                warnings = data[1]["blocks"][1]["english_warnings"]
                if key == "outside":
                    warnings[-1].update(clean_start=10000, clean_end=10015)
                elif key == "gap":
                    warnings[-1].update(start=88, end=103)
                elif key == "reused":
                    warnings[1].update(clean_start=55, clean_end=93)
                elif key == "totals":
                    summary["english_audit"]["sentences"] += 1
                elif key == "missing":
                    del summary["english_audit"]
                elif key == "duplicate":
                    data[2]["blocks"][1]["english_warnings"] = warnings
                elif key == "bad_rule":
                    warnings[0]["rules"] = ["hidden name"]
                else:
                    summary["english_audit"]["documents"] = True
                (self.folder / "audit.jsonl").write_text(
                    "".join(json.dumps(row) + "\n" for row in data), encoding="utf-8")
                files = {name: file_info(self.folder / name) for name in OUTPUTS}
                summary["integrity"] = manifest(summary, original["integrity"]["source_sha256"], files)
                (self.folder / "summary.json").write_text(json.dumps(summary), encoding="utf-8")
                with self.assertRaises(ValueError):
                    build_report(self.folder, self.page)
                self.assertFalse(self.page.exists())
