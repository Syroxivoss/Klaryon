"""The optional coherence audit must leave filtering and corpus matching unchanged."""

import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from klaryon.coherence import inspect_coherence
from klaryon.pipeline import run


PARAGRAPH = ("The library received a new collection of books. The books included a rare atlas "
             "of Japan. The atlas contained a map of Kyoto. The map showed the old roads through Kyoto.")


def _audit(directory):
    return [json.loads(line) for line in (directory / "audit.jsonl").read_text("utf-8").splitlines()]


class CoherencePipelineTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def test_cli_counts_whole_paragraphs_and_omits_structured_blocks_and_text(self):
        source, out = self.root / "page.html", self.root / "results"
        source.write_text("<nav>Hidden menu</nav><h2>Index</h2><pre>line</pre>"
                          f"<blockquote>Music.</blockquote><p>{PARAGRAPH}</p><p>Welcome.</p>",
                          encoding="utf-8")
        process = subprocess.run([sys.executable, "-B", "-m", "klaryon", "filter", str(source),
                                  "--audit-coherence", "--out", str(out)],
                                 capture_output=True, check=True)
        summary = json.loads(process.stdout)
        self.assertEqual(summary, json.loads((out / "summary.json").read_bytes()))
        blocks = _audit(out)[0]["blocks"]
        scored, short = [block["coherence"] for block in blocks if "coherence" in block]
        self.assertTrue(all("coherence" not in block for block in blocks[:4]))
        self.assertEqual(scored["status"], "scored")
        self.assertEqual(scored["sentences"], 4)
        self.assertIsNotNone(scored["score"])
        self.assertIsNone(short["score"])
        self.assertEqual(summary["coherence"], {
            "paragraphs": 2, "scored": 1, "skipped_partial": 0,
            "by_status": {"scored": 1, short["status"]: 1},
        })
        report = json.dumps([summary, blocks]).lower()
        for term in ("kyoto", "atlas", "library", "welcome", "hidden menu"):
            self.assertNotIn(term, report)

    def test_audit_does_not_change_mixed_review_or_exact_document_matching(self):
        source = self.root / "data.jsonl"
        original, audited = self.root / "original", self.root / "audited"
        sentence = "The archive opens its reading room every morning."
        text = f"{PARAGRAPH}\n\n{sentence} She go home. {sentence}\n\nThey is home."
        source.write_text("".join(json.dumps({"id": key, "text": text}) + "\n"
                                  for key in ("a", "b")), encoding="utf-8")
        opts = {"mode": "english", "review_repeats": True}
        old = run(source, original, **opts)
        new = run(source, audited, audit_coherence=True, **opts)
        for name in ("clean.jsonl", "review.jsonl"):
            self.assertEqual((original / name).read_bytes(), (audited / name).read_bytes())
        self.assertEqual(new["duplicates"], {"exact": 1})
        self.assertNotIn("coherence", old)
        self.assertEqual(new.pop("coherence"), {
            "paragraphs": 2, "scored": 2, "skipped_partial": 2, "by_status": {"scored": 2},
        })
        for report in (old, new):
            report.pop("processing_seconds")
        original_seal, audited_seal = old.pop("integrity"), new.pop("integrity")
        self.assertEqual(original_seal["source_sha256"], audited_seal["source_sha256"])
        for name in ("clean.jsonl", "review.jsonl"):
            self.assertEqual(original_seal["files"][name], audited_seal["files"][name])
        self.assertNotEqual(original_seal["files"]["audit.jsonl"]["sha256"],
                            audited_seal["files"]["audit.jsonl"]["sha256"])
        self.assertNotEqual(original_seal["checksum"], audited_seal["checksum"])
        self.assertEqual(old, new)
        rows = _audit(audited)
        for row in rows:
            whole, partial, review = row["blocks"]
            self.assertEqual(whole.pop("coherence")["status"], "scored")
            self.assertNotIn("coherence", partial)
            self.assertNotIn("coherence", review)
        self.assertEqual(rows, _audit(original))

    def test_masked_text_and_rebased_literal_ranges_reach_the_inspector(self):
        source, out = self.root / "page.html", self.root / "results"
        source.write_text("<p>Contact info@example.org and use <code>run()</code> today.</p>",
                          encoding="utf-8")
        with patch("klaryon.coherence.inspect_coherence", wraps=inspect_coherence) as inspect:
            run(source, out, audit_coherence=True)
        text = "Contact [EMAIL] and use run() today."
        start = text.index("run()")
        inspect.assert_called_once_with(text, literal_spans=((start, start + 5),))
        audit = json.dumps(_audit(out))
        for term in ("info@example.org", "run()"):
            self.assertNotIn(term, audit)

    def test_structured_only_input_has_empty_audit_counts(self):
        source, out = self.root / "page.html", self.root / "results"
        source.write_text("<pre>Some code</pre>", encoding="utf-8")
        summary = run(source, out, audit_coherence=True)
        self.assertEqual(summary["coherence"], {
            "paragraphs": 0, "scored": 0, "by_status": {}, "skipped_partial": 0,
        })
