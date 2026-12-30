"""Inspect similarity without removing documents based on ambiguous changes."""

import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from experiments.near_matching import evaluate, measure_web, web_report
from klaryon.dedup import Deduplicator
from klaryon.pipeline import run
from tests.test_dedup import ARTICLE, TYPO


class NearAuditTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.source = self.base / "edits.jsonl"
        texts = (ARTICLE, ARTICLE.replace("Tuesday", "Friday"), TYPO, ARTICLE, "Short.",
                 "She go to the bank.", ARTICLE.replace("Tuesday", "11 July"))
        rows = [{"id": str(i), "text": text} for i, text in enumerate(texts)]
        self.source.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")

    def test_annotation_leaves_each_policy_and_other_audits_intact(self):
        for policy, retained in (("none", 6), ("exact", 5), ("near", 4)):
            with self.subTest(policy=policy):
                baseline = self.base / policy
                audited = self.base / (policy + "-checked")
                params = dict(dedup=policy, audit_corpus=True, audit_density=True)
                reference = run(self.source, baseline, **params)
                result = run(self.source, audited, audit_near=True, **params)
                self.assertEqual(result["written"], retained)
                self.assertEqual(result["near_audit"]["candidates"], 3)
                self.assertEqual(result["near_audit"]["by_status"],
                                 {"eligible": 4, "word_count": 1, "empty": 1, "exact": 1})
                self.assertEqual(result["near_audit"]["by_reason"],
                                 {"word_change": 1, "internal_vowel": 1, "length_change": 1})
                for filename in ("clean.jsonl", "review.jsonl"):
                    self.assertEqual((baseline / filename).read_bytes(), (audited / filename).read_bytes())
                self.assertNotIn("near_audit", reference)
                self.assertEqual(reference["corpus"], result["corpus"])
                plain = (baseline / "audit.jsonl").read_bytes().splitlines()
                rows = (audited / "audit.jsonl").read_bytes().splitlines()
                for i, (before, after) in enumerate(zip(plain, rows, strict=True)):
                    item = json.loads(after)
                    candidate = item.pop("near_candidate", None)
                    if i in (1, 2, 6):
                        self.assertEqual(candidate["of"], "0")
                        self.assertGreaterEqual(candidate["similarity"], 0.90)
                        self.assertEqual(set(candidate), {"of", "similarity", "reason"})
                    else:
                        self.assertIsNone(candidate)
                    self.assertEqual(item, json.loads(before))
                    for word in (b"library", b"windws", b"Tuesday", b"Friday"):
                        self.assertNotIn(word, after)

    def test_cli_defaults_to_retaining_similar_revisions(self):
        dest = self.base / "result"
        proc = subprocess.run([sys.executable, "-B", "-m", "klaryon", "filter",
                               str(self.source), "--out", str(dest), "--audit-near"],
                              check=True, capture_output=True)
        summary = json.loads(proc.stdout)
        self.assertEqual(summary["dedup"], "exact")
        self.assertEqual(summary["duplicates"], {"exact": 1})
        self.assertEqual(summary["near_audit"]["candidates"], 3)
        self.assertEqual(summary, json.loads((dest / "summary.json").read_bytes()))

    def test_earlier_ambiguous_candidate_cannot_hide_valid_match(self):
        with Deduplicator(near=True, audit_near=True) as index:
            self.assertIsNone(index.check("a", ARTICLE.replace("Tuesday", "Friday")))
            self.assertIsNone(index.check("b", ARTICLE))
            match, candidate = index.assess("c", TYPO)
            self.assertEqual((match.of, candidate.of, candidate.reason), ("b", "b", "internal_vowel"))
            self.assertEqual(index.assess("x", ""), (None, None))

    def test_only_fingerprints_are_stored_and_next_session_verifies_matches(self):
        path = self.base / "scratch.sqlite"
        with Deduplicator(near=False, audit_near=True, path=str(path)) as index:
            self.assertEqual(index.assess("a", ARTICLE), (None, None))
        for term in (b"Tuesday", b"library", b"windows"):
            self.assertNotIn(term, path.read_bytes())
        with Deduplicator(near=False, audit_near=True, path=str(path)) as index:
            match, candidate = index.assess("b", TYPO)
            self.assertIsNone(match)
            self.assertEqual(candidate.of, "a")

    def test_controlled_revisions_and_variants(self):
        result = evaluate()
        for name, group in result["revisions"].items():
            with self.subTest(name=name):
                self.assertEqual(group["retained"], group["pairs"])
        self.assertEqual(result["variants"]["identical"]["exact"], 6)
        self.assertEqual(result["variants"]["vowel_omission"]["near"], 6)
        self.assertEqual(result["variants"]["typography"]["near"], 6)
        self.assertNotIn("museum", json.dumps(result))

    def test_coverage_counts_each_reason_once(self):
        values = ["", "short text.", "repeat " * 100, ARTICLE, ARTICLE, "x " * 8193,
                  ARTICLE + " visit https://example.org.", "x" * 262145, TYPO]
        with Deduplicator(near=False, audit_near=True) as index:
            for i, text in enumerate(values):
                index.assess(str(i), text)
            self.assertEqual(index.coverage.total(), len(values))
            self.assertEqual(index.coverage, {"empty": 1, "word_count": 2, "low_diversity": 1,
                                              "eligible": 2, "exact": 1, "code_like": 1,
                                              "character_limit": 1})

    def test_web_controls_include_skips_and_isolate_each_pair(self):
        with self.assertRaises(ValueError):
            web_report(self.base, "all")
        report = measure_web([ARTICLE, ARTICLE, "Short.", ARTICLE + " https://example.org"])
        self.assertEqual(report["natural"], {"articles": 4, "exact": 1, "candidates": 0})
        self.assertEqual(report["coverage"], {"eligible": 1, "exact": 1, "word_count": 1, "code_like": 1})
        for name, pair in report["paired"].items():
            self.assertEqual(pair["pairs"], 4)
            self.assertEqual(pair["excluded"], 2)
            self.assertEqual(pair["candidates"], 2)
            self.assertEqual(pair["near"], 2 if name == "vowel_omission" else 0)
        for term in ("example.org", "Tuesday", "windows", "museum"):
            self.assertNotIn(term, json.dumps(report))
