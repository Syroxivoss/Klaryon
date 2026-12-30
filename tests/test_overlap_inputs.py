"""Pre-filter checks keep record numbers separate from clean row positions."""
from contextlib import redirect_stdout, redirect_stderr
import csv
import gzip
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from klaryon.cli import main
from klaryon.overlap import compare_runs
from klaryon.pipeline import run
from klaryon.records import sourced_records


class OriginalInputTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def build(self, name, records, *, kind="html", table=False, mode="combined"):
        path = self.root / (name + (".csv.gz" if table else ".jsonl"))
        if table:
            with gzip.open(path, "wt", encoding="utf-8", newline="") as stream:
                output = csv.writer(stream)
                output.writerow(["id", kind, "source"])
                output.writerow([])
                output.writerows(records)
        else:
            rows = (json.dumps({"id": key, kind: text, "source": group}) for key, text, group in records)
            path.write_text("\n" + "\n\n".join(rows), encoding="utf-8")
        directory = self.root / name
        run(path, directory, mode=mode, dedup="exact")
        return directory, path

    def test_parse_both_files_once_for_sources_content_and_ids(self):
        page = "<p>Visitors walk across the private bridge each morning.</p>"
        nav = "<nav>private page\nprivate@example.org</nav>"
        a, p = self.build("first", [("private-1", nav, "left-key"), ("private-2", page, "left-key"),
                                    ("private-3", page, "key-both"), ("private-4", nav, "key-both"),
                                    ("private-5", " \t", "left-key")])
        b, q = self.build("second", [("private-2", nav, "right-key"), ("other", page, "key-both"),
                                      ("another", nav, "right-key"), ("last", "", "right-key")], table=True)
        files = {f: f.read_bytes() for f in self.root.rglob("*") if f.is_file()}
        before = compare_runs(a, b, examples=4)
        with patch("klaryon.input_overlap.sourced_records", wraps=sourced_records) as read:
            info = compare_runs(a, b, examples=4, source_groups=(p, q), originals=(str(p), str(q)),
                                match_ids=True)
        self.assertEqual(read.call_count, 2)
        self.assertEqual(info.pop("originals"), {
            "distinct_shared": 2,
            "left": {"records": 5, "blank_records": 1, "distinct_contents": 2, "records_with_shared_content": 4},
            "right": {"records": 4, "blank_records": 1, "distinct_contents": 2, "records_with_shared_content": 3},
            "examples": [
                {"left_record": 1, "right_record": 1, "left_count": 2, "right_count": 2},
                {"left_record": 2, "right_record": 2, "left_count": 2, "right_count": 1},
            ],
        })
        self.assertEqual(info.pop("original_ids")["examples"], [
            {"left_record": 2, "right_record": 1, "left_count": 1, "right_count": 1}])
        self.assertEqual(info.pop("source_groups")["distinct_shared"], 1)
        self.assertTrue(info.pop("text_overlap"))
        self.assertEqual(info, before)
        self.assertEqual(files, {f: f.read_bytes() for f in self.root.rglob("*") if f.is_file()})

    def test_omitted_and_masked_content_is_checked_even_without_a_group(self):
        for i, body in enumerate(("<nav>private@example.org</nav>", "<p>Write to private@example.org today.</p>")):
            a, p = self.build("left" + str(i), [("private-1", body, "")])
            b, q = self.build("right" + str(i), [("private-2", body, "")], mode="baseline")
            self.assertFalse(compare_runs(a, b)["overlap"])
            args = ["overlap", str(a), str(b), "--originals", str(p), str(q), "--examples", "1"]
            for extra, status in (([], 0), (["--fail-on-match"], 3)):
                with redirect_stdout(StringIO()) as output:
                    self.assertEqual(main(args + extra), status)
                found = json.loads(output.getvalue())
                self.assertFalse(found["text_overlap"])
                self.assertTrue(found["overlap"])
                self.assertNotIn("source_groups", found)
                self.assertNotIn("original_ids", found)
                self.assertEqual(found["originals"]["distinct_shared"], 1)
                for secret in ("private", "example.org", "sha256", p.name, q.name, "Write"):
                    self.assertNotIn(secret, output.getvalue())

    def test_content_is_exact_and_ignores_blank_records(self):
        docs = ["", "   ", "\u2003", "<nav>é</nav>", "<nav>A</nav>", "<nav>B</nav> "]
        other = ["", "   ", "\u2003", "<nav>e\u0301</nav>", "<nav>a</nav>", "<nav>B</nav>"]
        a, p = self.build("first", [(str(i), s, "") for i, s in enumerate(docs)])
        b, q = self.build("second", [(str(i), s, "") for i, s in enumerate(other)])
        found = compare_runs(a, b, originals=(p, q), passage_words=8, passage_mode="folded")
        self.assertFalse(found["overlap"])
        self.assertNotIn("examples", found["originals"])
        self.assertEqual(found["originals"]["left"]["blank_records"], 3)
        self.assertEqual(found["originals"]["right"]["distinct_contents"], 3)
        with redirect_stdout(StringIO()) as output:
            code = main(["overlap", str(a), str(b), "--originals", str(p), str(q),
                         "--match-ids", "--fail-on-match"])
        self.assertEqual(code, 3)
        check = json.loads(output.getvalue())
        self.assertEqual(check["original_ids"]["distinct_shared"], 6)
        self.assertEqual(check["original_ids"]["right"]["records_with_shared_ids"], 6)
        self.assertEqual(check["originals"], found["originals"])

    def test_same_content_across_types_and_standalone_files(self):
        p, q = self.root / "left.html", self.root / "right.txt"
        p.write_text("<nav>First example.</nav>", encoding="utf-8")
        q.write_text(p.read_text(encoding="utf-8"), encoding="utf-8-sig")
        a, b = self.root / "left", self.root / "right"
        run(p, a)
        run(q, b)
        data = compare_runs(a, b, originals=(p, q))
        self.assertTrue(data["overlap"])
        self.assertFalse(data["text_overlap"])
        self.assertEqual(data["originals"]["distinct_shared"], 1)
        self.assertNotIn("original_ids", data)

    def test_invalid_or_changed_input_stops_all_checks_without_results(self):
        a, p = self.build("first", [("a", "<nav>Text</nav>", "same")])
        b, q = self.build("second", [("b", "<nav>Text</nav>", "same")])
        for paths in ((), (p,), [p, q], (p, q, p), (p, 2), (a, q), (q, p)):
            with self.subTest(paths=paths), self.assertRaises(ValueError):
                compare_runs(a, b, source_groups=(p, q), originals=paths)
        for setting in (True, 1, "yes", None):
            with self.assertRaisesRegex(ValueError, "match-ids"):
                compare_runs(a, b, match_ids=setting)
        with self.assertRaisesRegex(ValueError, "match-ids"):
            compare_runs(a, b, originals=(p, q), match_ids=1)
        args = ["overlap", str(a), str(b), "--originals", str(p), str(q)]
        for bad in ("invalid", "", p.read_text(encoding="utf-8")):
            q.write_text(bad, encoding="utf-8")
            with redirect_stdout(StringIO()) as out, redirect_stderr(StringIO()) as err:
                self.assertEqual(main(args + ["--match-ids", "--fail-on-match"]), 1)
            self.assertEqual(out.getvalue(), "")
            self.assertIn("klaryon", err.getvalue())
