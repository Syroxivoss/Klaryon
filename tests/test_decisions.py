"""End-to-end review summaries, agreement checks and limited output fields."""

from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from klaryon.cli import main
from klaryon.decisions import summarize_decisions
from klaryon.pipeline import run
from klaryon.review import build_review


class DecisionTests(unittest.TestCase):
    def setUp(self):
        scratch = TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        self.source = self.root / "source.jsonl"
        self.folder = self.root / "filtered"
        self.body = "The team collected three samples beside the old lighthouse on a windy morning."
        items = [
            {"id": "private-a", "html": f"<article><h1>Survey</h1><p>{self.body}</p>"
                                        "<figcaption>October at the lighthouse.</figcaption></article>"},
            {"id": "private-b", "text": "She go home. " + self.body},
            {"id": "private-c", "html": "<aside><p>Some notes about the spring expedition.</p></aside>"},
            {"id": "private-d", "text": "She go home. The library has reopened after two years."},
        ]
        self.source.write_text("".join(json.dumps(obj) + "\n" for obj in items), encoding="utf-8")
        run(self.source, self.folder, article_body=True, mode="english")
        self.counter = 0

    def export(self, choices, **options):
        self.counter += 1
        path = self.root / f"selection-{self.counter}.html"
        build_review(self.folder, path, **options)
        text = path.read_text(encoding="utf-8")
        data = json.loads(text.split('id="data" type="application/json">')[1].split("</script>", 1)[0])
        return {
            "schema": "klaryon.review.v1", "page": data["page"],
            "selection": [r["row"] for r in data["rows"]],
            "decisions": [{"row": row, "choice": choice} for row, choice in choices.items()],
        }

    def save(self, obj):
        self.counter += 1
        path = self.root / f"notes-{self.counter}.json"
        path.write_text(json.dumps(obj), encoding="utf-8")
        return path

    def test_empty_progress_and_an_empty_queue(self):
        report = summarize_decisions(self.folder)
        self.assertEqual(report["totals"], dict(rows=5, pending=5, excluded=0, later=0, reconsider=0))
        self.assertEqual(report["next_pending"], 1)
        self.assertNotIn("examples", report)
        self.assertEqual(report["by_reason"]["subject_agreement"]["pending"], 2)
        src, other = self.root / "test.txt", self.root / "other"
        src.write_text(self.body, encoding="utf-8")
        run(src, other)
        empty = summarize_decisions(other, examples=2)
        self.assertEqual(empty["totals"]["rows"], 0)
        self.assertFalse(empty["by_reason"])
        self.assertIsNone(empty["next_pending"])

    def test_agreeing_pages_count_once_even_with_filters_and_hidden_excerpts(self):
        before = {p: p.read_bytes() for p in self.folder.iterdir()}
        page1 = self.save(self.export({1: "excluded", 3: "later"}, limit=3))
        page2 = self.save(self.export({3: "later", 5: "reconsider"}, reason="subject_agreement",
                                      hide_text=True))
        page3 = self.save(self.export({2: "reconsider"}, limit=3, hide_text=True))
        report = summarize_decisions(self.folder, [page1, page2, page1, page3], examples=1)
        self.assertEqual(report, summarize_decisions(self.folder, [page3, page1, page2, page1], examples=1))
        self.assertEqual(report["files"], 4)
        self.assertEqual(report["pages"], 2)
        self.assertEqual(report["recorded"], 4)
        self.assertEqual(report["selected"], 4)
        self.assertEqual(report["repeated_decisions"], 3)
        self.assertEqual(report["next_pending"], 4)
        self.assertEqual(report["totals"], dict(rows=5, excluded=1, reconsider=2, later=1, pending=1))
        self.assertEqual(report["by_reason"]["subject_agreement"],
                         dict(rows=2, excluded=0, reconsider=1, later=1, pending=0))
        self.assertEqual(report["by_state"]["empty"]["pending"], 1)
        self.assertEqual(report["by_state"]["duplicate"]["later"], 1)
        self.assertEqual(report["by_state"]["written"]["reconsider"], 2)
        self.assertEqual([row["row"] for row in report["examples"]["reconsider"]], [2])
        item, = report["examples"]["later"]
        self.assertEqual((item["document"], item["block"], item["start"], item["end"]), (2, 0, 0, 12))
        self.assertEqual(set(item), {"row", "document", "block", "state", "start", "end", "reasons"})
        for term in ("lighthouse", "expedition", "She go", "private-", "Survey", "notes-", str(self.root)):
            self.assertNotIn(term, json.dumps(report))
        self.assertEqual(before, {p: p.read_bytes() for p in self.folder.iterdir()})

    def test_old_exports_require_a_verifiable_selection(self):
        for options, choices in [({}, {1: "later"}), ({"limit": 2}, {1: "later", 2: "excluded"})]:
            data = self.export(choices, **options)
            del data["selection"]
            result = summarize_decisions(self.folder, [self.save(data)])
            self.assertEqual(result["recorded"], len(choices))
        filtered = self.export({3: "later"}, reason="subject_agreement")
        del filtered["selection"]
        with self.assertRaisesRegex(ValueError, "older exports"):
            summarize_decisions(self.folder, [self.save(filtered)])

    def test_mismatched_run_changed_output_or_conflict_aborts(self):
        first = self.save(self.export({2: "reconsider"}))
        second = self.save(self.export({2: "excluded"}, start=2, limit=2))
        with self.assertRaisesRegex(ValueError, "Conflicting decisions at review row 2"):
            summarize_decisions(self.folder, [first, second])
        other = self.root / "other"
        run(self.source, other, article_body=True, mode="english", audit_density=True)
        with self.assertRaisesRegex(ValueError, "Wrong run"):
            summarize_decisions(other, [first])
        with (self.folder / "clean.jsonl").open("ab") as stream:
            stream.write(b" ")
        with self.assertRaisesRegex(ValueError, "clean.jsonl"):
            summarize_decisions(self.folder, [first])

    def test_invalid_choices_tampered_selections_and_duplicates(self):
        good = self.export({1: "excluded"}, limit=2)
        item = good["decisions"][0]
        invalid = [{"schema": "unknown"}, {"page": ""}, {"extra": "value"}, {"selection": None}]
        invalid += [{"selection": v} for v in [[1], [2, 1], [1, 2, 2], [1, 2, 6], [True, 2],
                                               ["1", 2], [1, 2.0], [], [1] * 501]]
        invalid += [{"decisions": v} for v in [
            [item, item], [item] * 501, [None], [1], {}, None, [{}], [dict(item, choice="other")],
            [dict(item, row=3)], [dict(item, row=1.0)], [dict(item, row=True)], [dict(item, row=0)],
            [dict(item, choice=None)], [dict(item, text="sensitive")],
        ]]
        for fields in invalid:
            with self.subTest(fields=list(fields)):
                with self.assertRaisesRegex(ValueError, "Decision file 1"):
                    summarize_decisions(self.folder, [self.save({**good, **fields})])

    def test_invalid_json_limits_and_nonfiles(self):
        for invalid in (b'\xff', b'{}{}', b'{"page":"a","page":"b"}',
                        b'[NaN]', b'[' * 2000, b' ' * (128 * 1024 + 1)):
            path = self.root / "invalid.json"
            path.write_bytes(invalid)
            with self.assertRaisesRegex(ValueError, "Decision file 1"):
                summarize_decisions(self.folder, [path])
        for path in (self.root, self.root / "missing.json"):
            with self.assertRaisesRegex(ValueError, "regular decision file"):
                summarize_decisions(self.folder, [path])
        for size in (True, -1, 101, 2.5):
            with self.assertRaisesRegex(ValueError, "examples"):
                summarize_decisions(self.folder, examples=size)

    def test_cli_exit_codes_and_no_partial_reports(self):
        accepted = self.save(self.export({1: "excluded", 2: "later", 3: "later",
                                          4: "excluded", 5: "excluded"}))
        reconsider = self.save(self.export({2: "reconsider"}))
        for files, flags, expected in [
            ([], [], 0), ([accepted], ["--fail-on-reconsider"], 0),
            ([reconsider], [], 0), ([reconsider], ["--examples", "1", "--fail-on-reconsider"], 3),
            ([reconsider, accepted], [], 1),
        ]:
            stdout, stderr = StringIO(), StringIO()
            with redirect_stdout(stdout), redirect_stderr(stderr):
                status = main(["decisions", str(self.folder), *map(str, files), *flags])
            self.assertEqual(status, expected)
            if status == 1:
                self.assertFalse(stdout.getvalue())
                self.assertIn("Conflicting decisions", stderr.getvalue())
            else:
                self.assertFalse(stderr.getvalue())
                info = json.loads(stdout.getvalue())
                if accepted in files:
                    self.assertIsNone(info["next_pending"])
                if status == 3:
                    self.assertEqual(info["examples"]["reconsider"][0]["row"], 2)
