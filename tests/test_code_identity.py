"""Preserve written code when comparing whole documents."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from klaryon.dedup import Deduplicator
from klaryon.pipeline import run
from klaryon.verify import verify_run
from tests.test_dedup import ARTICLE, TYPO


class CodeIdentityTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def run_rows(self, name, records, **options):
        path = self.root / (name + ".jsonl")
        out = self.root / name
        path.write_text("".join(json.dumps({"id": str(i), key: value}) + "\n"
                                for i, (key, value) in enumerate(records)), encoding="utf-8")
        details = run(path, out, audit_near=True, **options)
        self.assertTrue(verify_run(out, source=path)["verified"])
        values = [json.loads(line) for line in (out / "clean.jsonl").read_bytes().splitlines()]
        audit = [json.loads(line) for line in (out / "audit.jsonl").read_bytes().splitlines()]
        return details, values, audit

    def test_preserve_indentation_case_whitespace_and_unicode_in_both_formats(self):
        samples = [
            "if ready:\n  pass\n  stop", "if ready:\n  pass\nstop", "if ready:\n pass\n stop",
            "echo a  b", "echo a b", "cafe\u0301", "café", "Echo a b",
        ]
        rows = [("text", "```\n" + sample + "\n```") for sample in samples]
        rows += [("html", "<pre>" + sample + "</pre>") for sample in samples]
        for policy in ("none", "exact", "near"):
            report, values, audit = self.run_rows(policy, rows, dedup=policy)
            self.assertEqual([v["text"] for v in values],
                             samples * (2 if policy == "none" else 1))
            self.assertEqual(report["near_audit"]["by_status"],
                             {"code_like": len(samples), "exact": len(samples)})
            for i, row in enumerate(audit[len(samples):]):
                self.assertIsNone(row.get("near_candidate"))
                if policy != "none":
                    self.assertEqual(row["duplicate"], {"of": str(i), "kind": "exact",
                                                        "similarity": 1.0})

    def test_mixed_document_typo_is_not_a_near_match_inside_structural_code(self):
        articles = [ARTICLE, TYPO, ARTICLE]
        for i, records in enumerate((
            [("html", f"<p>Useful notes about the example below.</p><pre>{text}</pre>")
             for text in articles],
            [("text", f"{text}\n\n```\necho information\n```") for text in articles],
        )):
            summary, cleaned, _ = self.run_rows(str(i), records, dedup="near")
            self.assertEqual(len(cleaned), 2)
            self.assertEqual(summary["duplicates"], {"exact": 1})
            self.assertEqual(summary["near_audit"]["by_status"], {"code_like": 2, "exact": 1})

    def test_excluded_code_does_not_disable_prose_comparison(self):
        records = [("html", f"<aside><pre>example</pre></aside><p>{text}</p>")
                   for text in (ARTICLE, TYPO)]
        report, values, _ = self.run_rows("prose", records, dedup="near")
        self.assertEqual(len(values), 1)
        self.assertEqual(report["duplicates"], {"near": 1})
        self.assertEqual(report["near_audit"]["by_status"], {"eligible": 2})

    def test_normalized_prose_does_not_claim_code_even_if_normalized_keys_agree(self):
        for first in (True, False):
            with Deduplicator() as index:
                a, b = ("echo  value", False), ("echo value", True)
                if not first:
                    a, b = b, a
                self.assertIsNone(index.check("a", a[0], has_code=a[1]))
                self.assertIsNone(index.check("b", b[0], has_code=b[1]))
                self.assertEqual(index.check("c", b[0], has_code=b[1]).of, "b")
                self.assertEqual(index.check("d", a[0], has_code=a[1]).of, "a")

    def test_reopening_an_index_retains_line_and_boundary_rules(self):
        path = str(self.root / "index.sqlite")
        with Deduplicator(path=path) as index:
            self.assertIsNone(index.check("original", "a\r\nb", has_code=True))
            self.assertIsNone(index.check("prose", "a\nb"))
            self.assertIsNone(index.check("blank", "a\nb\n", has_code=True))
        with Deduplicator(path=path) as index:
            self.assertEqual(index.check("code", "a\nb", has_code=True).of, "original")
            self.assertEqual(index.check("end", "a\rb\r", has_code=True).of, "blank")
            self.assertEqual(index.check("plain", "a\nb").of, "prose")
