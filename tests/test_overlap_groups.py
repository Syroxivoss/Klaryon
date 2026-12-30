"""Compare source keys from original inputs without publishing identifiers."""

from contextlib import redirect_stderr, redirect_stdout
import csv
import gzip
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from klaryon.cli import main
from klaryon.overlap import compare_runs
from klaryon.pipeline import run


class SourceGroups(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def build(self, name, entries, *, table=False, **options):
        path = self.root / (name + (".tsv.gz" if table else ".jsonl"))
        rows = [{"id": f"private-{i}", "html": html, "source": group}
                for i, (group, html) in enumerate(entries)]
        if table:
            with gzip.open(path, "wt", encoding="utf-8", newline="") as stream:
                writer = csv.DictWriter(stream, ["id", "html", "source"], delimiter="\t")
                writer.writeheader()
                writer.writerows(rows)
        else:
            path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
        folder = self.root / name
        run(path, folder, **options)
        return folder, path

    def test_counts_include_duplicates_and_hidden_pages_before_filtering(self):
        group = "private-publisher"
        page = "<p>Residents planted trees beside the school.</p>"
        a, p = self.build("a", [(group, "<nav>Menu</nav>"), ("local", page), (group, page)])
        b, q = self.build("b", [("other", "<p>Visitors admired the restored bridge.</p>"),
                                (group, "<footer>Contact</footer>")], table=True)
        original = {f: f.read_bytes() for f in self.root.rglob("*") if f.is_file()}
        plain = compare_runs(a, b)
        self.assertNotIn("source_groups", plain)
        self.assertNotIn("text_overlap", plain)
        self.assertFalse(plain["overlap"])
        result = compare_runs(a, b, source_groups=(p, q), examples=5)
        self.assertTrue(result["overlap"])
        self.assertFalse(result["text_overlap"])
        self.assertEqual(result["left"]["documents_with_overlap"], 0)
        self.assertEqual(result["left"]["documents"], 1)
        self.assertEqual(result["source_groups"], {
            "distinct_shared": 1,
            "left": {"records": 3, "groups": 2, "records_in_shared_groups": 2},
            "right": {"records": 2, "groups": 2, "records_in_shared_groups": 1},
            "examples": [{"left_record": 1, "right_record": 2, "left_count": 2, "right_count": 1}],
        })
        self.assertNotIn("private", json.dumps(result))
        self.assertNotIn("Residents", json.dumps(result))
        self.assertEqual(original, {f: f.read_bytes() for f in self.root.rglob("*") if f.is_file()})

    def test_one_example_per_group_sorted_by_total_then_input_order(self):
        def rows(groups):
            return [(s, "<nav>Menu</nav>") for s in groups]
        a, p = self.build("a", rows("bcaa"))
        b, q = self.build("b", rows("acba"))
        info = compare_runs(a, b, source_groups=(p, q), examples=2)
        self.assertEqual(info["source_groups"]["distinct_shared"], 3)
        self.assertEqual(info["source_groups"]["examples"], [
            {"left_record": 3, "right_record": 1, "left_count": 2, "right_count": 2},
            {"left_record": 1, "right_record": 3, "left_count": 1, "right_count": 1},
        ])
        self.assertEqual(info["left"]["documents"], 0)
        self.assertEqual(info["right"]["documents"], 0)
        self.assertTrue(info["overlap"])

    def test_exact_group_keys_preserve_case_spaces_and_unicode(self):
        a, p = self.build("a", [("alpha", "<nav>A</nav>"), ("é", "<nav>B</nav>")])
        b, q = self.build("b", [("Alpha", "<nav>C</nav>"), ("alpha ", "<nav>D</nav>"),
                                ("e\u0301", "<nav>E</nav>")])
        info = compare_runs(a, b, source_groups=(p, q))
        self.assertFalse(info["overlap"])
        self.assertEqual(info["source_groups"]["distinct_shared"], 0)
        self.assertNotIn("examples", info["source_groups"])

    def test_text_can_overlap_between_independent_groups(self):
        page = "<p>The library keeps its reading room open every Friday.</p>"
        a, p = self.build("a", [("first", page)], review_boilerplate=True)
        b, q = self.build("b", [("second", page)])
        result = compare_runs(a, b, source_groups=(p, q), passage_words=8, examples=1)
        self.assertTrue(result["text_overlap"])
        self.assertTrue(result["overlap"])
        self.assertEqual(result["source_groups"]["distinct_shared"], 0)
        self.assertEqual(result["distinct_shared_documents"], 1)
        self.assertGreater(result["distinct_shared_passages"], 0)

    def test_bad_groups_fail_without_a_partial_answer(self):
        a, p = self.build("a", [("local", "<p>Keep the window shut.</p>")])
        for i, bad in enumerate((None, 55, "   ", "", "x" * 257, [], "\ud800")):
            b, q = self.build(f"b{i}", [("local", "<nav>One</nav>"), (bad, "<nav>Two</nav>")])
            with self.subTest(i=i), self.assertRaisesRegex(ValueError, "right input record 2"):
                compare_runs(a, b, source_groups=(p, q))
        with redirect_stdout(StringIO()) as out, redirect_stderr(StringIO()) as err:
            code = main(["overlap", str(b), str(a), "--source-groups", str(q), str(p)])
        self.assertEqual(code, 1)
        self.assertEqual(out.getvalue(), "")
        self.assertIn("left input record 2", err.getvalue())

    def test_require_the_two_matching_parsed_inputs(self):
        a, p = self.build("a", [("publisher", "<p>One sentence is enough.</p>")])
        b, q = self.build("b", [("other", "<nav>Test</nav>")])
        with self.assertRaisesRegex(ValueError, "differ from the left run"):
            compare_runs(a, b, source_groups=(q, p))
        for bad in ((p,), (p, q, p), "xy", (p, 2)):
            with self.assertRaisesRegex(ValueError, "two original"):
                compare_runs(a, b, source_groups=bad)
        row = json.loads(q.read_bytes())
        q.write_text("\n" + json.dumps(row, sort_keys=True) + "\n", encoding="utf-8")
        self.assertFalse(compare_runs(a, b, source_groups=(p, q))["overlap"])
        for key, value in (("source", "publisher"), ("id", "new"), ("html", "<nav>Changed</nav>")):
            q.write_text(json.dumps({**row, key: value}) + "\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "differ from the right run"):
                compare_runs(a, b, source_groups=(p, q))
        q.write_bytes(b"")
        with self.assertRaisesRegex(ValueError, "differ from the right run"):
            compare_runs(a, b, source_groups=(p, q))

    def test_cli_returns_three_for_a_shared_group_alone(self):
        a, p = self.build("a", [("shared", "<nav>Main</nav>")])
        b, q = self.build("b", [("shared", "<nav>Side</nav>")])
        args = ["overlap", str(a), str(b), "--source-groups", str(p), str(q)]
        for suffix, status in (([], 0), (["--fail-on-match"], 3)):
            with redirect_stdout(StringIO()) as out:
                self.assertEqual(main(args + suffix), status)
            self.assertFalse(json.loads(out.getvalue())["text_overlap"])
            self.assertNotIn("publisher", out.getvalue())
