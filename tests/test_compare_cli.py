"""Optional Node comparison against real Klaryon output streams."""

import json
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
import unittest

from klaryon.pipeline import run


NODE = shutil.which("node")
TOOL = Path(__file__).resolve().parents[1] / "experiments" / "compare_runs.mjs"


@unittest.skipUnless(NODE, "Node.js is optional")
class CompareCliTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def process(self, name, texts, **options):
        path, out = self.root / (name + ".jsonl"), self.root / name
        with path.open("x", encoding="utf-8") as stream:
            for i, text in enumerate(texts):
                stream.write(json.dumps({"id": f"private-{i}", "text": text}) + "\n")
        run(path, out, dedup="none", **options)
        return out

    def compare(self, *args, success=True):
        proc = subprocess.run([NODE, TOOL, *args], capture_output=True, timeout=30)
        self.assertEqual(proc.returncode == 0, success, proc.stderr)
        for part in (b"private-", b"confidential", b"12345", b"unavailable-path"):
            self.assertNotIn(part, proc.stdout + proc.stderr)
        if success:
            self.assertFalse(proc.stderr)
            return json.loads(proc.stdout)
        self.assertFalse(proc.stdout)
        self.assertTrue(proc.stderr)

    def test_cli_reports_only_counts_categories_and_one_based_input_rows(self):
        before = ["The confidential note lists 12345 mW.", "Do not open. Close.",
                  "We had 42 samples. We tested 42.", "A different paragraph."]
        after = ["The confidential note lists 12345 MW.", "Open. Do not close.",
                 "We had 42 samples.", "A new paragraph."]
        left, right = self.process("original", before), self.process("candidate", after)
        basic = self.compare(left, right)
        self.assertEqual(basic["flagged"], 0)
        self.assertNotIn("context", basic)
        report = self.compare("--context", left, right)
        self.assertEqual(report["context"]["additional_flagged"], 3)
        self.assertEqual([s["row"] for s in report["sample"]], [1, 2, 3])
        self.assertEqual([s["details"] for s in report["sample"]],
                         [["number_context_change"], ["negation_context_change"], ["number_count_loss"]])

    def test_review_trace_replays_sentence_offsets_and_later_copies(self):
        sentence = "The archive lists 12345 exhibits in its confidential catalogue."
        texts = ["Rain stopped. She go past the İzmir archive \U0001f5c2. Boats sailed.",
                 f"Doors opened. {sentence} Rain stopped. {sentence} Boats sailed."]
        control = self.process("control", texts)
        candidate = self.process("candidate", texts, mode="english", review_repeats=True)
        report = self.compare("--trace-review", "--context", control, candidate)
        self.assertEqual(report["review_trace"], {
            "checked": 2, "explained": 2, "explained_entries": 2, "unresolved": 0,
            "additions_only": 0, "unresolved_rows": [],
        })
        self.assertEqual(report["sample"][0]["review"], "explained")
        queue = candidate / "review.jsonl"
        original = queue.read_bytes().splitlines()
        self.assertEqual(len(original), 2)
        first, second = [json.loads(line) for line in original]
        for change in ({"end": first["end"] + 1}, {"text": "short"}, {"index": 4}):
            queue.write_text(json.dumps(first | change) + "\n" + json.dumps(second) + "\n",
                             encoding="utf-8")
            self.compare("--trace-review", control, candidate, success=False)
        queue.write_bytes(b"\n".join(reversed(original)) + b"\n")
        self.compare("--trace-review", control, candidate, success=False)
        # The default comparison reads only the clean and audit streams.
        self.assertEqual(self.compare(control, candidate)["modified"], 2)

    def test_whole_review_can_explain_a_disappeared_document(self):
        control = self.process("control", ["A confidential paragraph with 12345 entries."])
        candidate = self.process("candidate", ["She go home."])
        trace = self.compare("--trace-review", control, candidate)["review_trace"]
        self.assertEqual(trace["unresolved_rows"], [1])
        texts = ["Home | About | Contact | Help | Services | Products | Support",
                 "00:45:23,991 --> 00:46:03,004", "They bought an car."]
        retained = self.process("retained", texts)
        excluded = self.process("excluded", texts, mode="english", review_noise=True)
        report = self.compare("--trace-review", retained, excluded)
        self.assertEqual(report["disappeared"], 3)
        self.assertEqual(report["review_trace"]["explained"], 3)
        self.assertTrue(all(row["review"] == "explained" for row in report["sample"]))

    def test_bad_arguments_and_missing_or_invalid_inputs_fail_without_leaks(self):
        original = self.process("original", ["A confidential document."])
        candidate = self.process("candidate", ["A confidential document."])
        self.compare("--unknown", original, candidate, success=False)
        self.compare("--context", original, self.root / "unavailable-path", success=False)
        with (candidate / "audit.jsonl").open("ab") as stream:
            stream.write(b"invalid confidential private-12345\n")
        self.compare("--context", original, candidate, success=False)

    def test_invalid_utf8_is_never_silently_replaced(self):
        source = self.process("original", ["A confidential document."])
        other = self.process("candidate", ["A confidential document."])
        file = other / "clean.jsonl"
        file.write_bytes(file.read_bytes().replace(b"document", b"doc\xffment"))
        self.compare("--trace-review", source, other, success=False)

    def test_many_rows_cross_stream_buffers_without_losing_alignment(self):
        original = self.process("original", ("Take 15 cm of the string." for _ in range(1500)))
        candidate = self.process("candidate", ("Take 15 mm of the string." for _ in range(1500)))
        result = self.compare("--context", original, candidate)
        self.assertEqual(result["documents"], 1500)
        self.assertEqual(result["context"]["number_context_change"], 1500)
        self.assertEqual(len(result["sample"]), 20)
