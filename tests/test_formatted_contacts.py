"""Formatting marks in contacts must not change nearby spelling, code or offsets."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from klaryon import filter_document
from klaryon.contacts import mask
from klaryon.pipeline import run
from klaryon.verify import verify_run


_MARKS = "\u00ad\u200b\u200c\u200d\u200e\u200f\u2060\ufeff"
_ADDRESSES = [
    ("o'neil+desk@example.org", "[EMAIL]"),
    ("192.0.2.80", "[IP]"),
    ("2001:db8::17", "[IP]"),
    ("[::ffff:192.0.2.6]", "[IP]"),
    ("fe80::1%en0.7", "[IP]"),
]


class FormattedContactTests(unittest.TestCase):
    def test_every_interior_position_preserves_neighboring_controls(self):
        prefix = "👩\u200d🔬 Ｔｅｓｔ \u2060prefix\u200e("
        tail = ") می\u200cروم \ufeffafter."
        for raw, tag in _ADDRESSES:
            for mark in _MARKS:
                for i in range(1, len(raw)):
                    value = prefix + raw[:i] + mark + raw[i:] + tail
                    self.assertEqual(mask(value), (prefix + tag + tail, 1), repr(value))

    def test_full_width_and_interspersed_joiners_with_ports(self):
        inputs = [
            ("Ｔｅｓｔ＠ｅｘａｍｐｌｅ．ｏｒｇ", "[EMAIL]"),
            ("１９２．０．２．１５:８０", "[IP]:８０"),
            ("２００１：ｄｂ８：：１： details", "[IP]： details"),
            ("［２００１:db8：：１０］：４４３", "[IP]：４４３"),
            ("[\ufeff\ufeff::ffff:1\u200d\u200d92.0.2.19]", "[IP]"),
            ("Host\u20602001:db8::1", "Host\u2060[IP]"),
        ]
        before, after = (", ".join(values) for values in zip(*inputs))
        self.assertEqual(mask(before), (after, len(inputs)))
        self.assertEqual(mask(after), (after, 0))

    def test_invisible_boundaries_between_distinct_addresses(self):
        items = [("one@example.org", "[EMAIL]"), ("192.0.2.8", "[IP]"), ("2001:db8::1", "[IP]")]
        for mark in _MARKS:
            for first, label1 in items:
                for second, label2 in items:
                    pair = first + mark + second
                    self.assertEqual(mask(pair), (label1 + mark + label2, 2), repr(pair))

    def test_formatting_marks_in_code_and_normal_text(self):
        for mark in _MARKS:
            snippet = f"values{mark}[::1] + data[{mark}::1{mark}]"
            for raw in [snippet, "std::vector", "Ｃ：：Ｄ", "１０：３５", "v１．２．３",
                        f"جمله{mark}ها", "👩\u200d🔬", "x\u00ady", "not @ an address"]:
                self.assertEqual(mask(raw), (raw, 0))
            code = f"  value = {snippet}\n  host = '192.0.{mark}2.9'"
            out = filter_document(f"<pre>{code}</pre>", input_format="html")
            self.assertEqual(out.text, f"  value = {snippet}\n  host = '[IP]'")
            original = filter_document(f"<pre>{code}</pre>", input_format="html", mask_contacts=False)
            self.assertEqual(original.text, code)

    def test_literal_boundaries_and_punctuation(self):
        html = ("<p>The desk at o&shy;neil＠example.org invites you to run "
                "<code>start()</code> today. She go home.</p>")
        result = filter_document(html, input_format="html", mode="english")
        row, = result.decisions
        (left, right), = row.block.literal_spans
        self.assertEqual(row.block.text[left:right], "start()")
        self.assertEqual(result.text, "The desk at [EMAIL] invites you to run start() today.")
        split = "<p>Check work&shy;<code>desk</code>@example.org first. She go home.</p>"
        result = filter_document(split, input_format="html", mode="english")
        self.assertEqual(result.text, "Check [EMAIL] first. She go home.")
        self.assertEqual(result.decisions[0].block.literal_spans, ((0, len(result.text)),))

    def test_pipeline_masks_before_writes_and_rebases_sentence_review(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            source, out = root / "data.jsonl", root / "run"
            entries = [
                {"id": "one", "html": "<p>For details contact summit&shy;desk＠example.org today. "
                                      "She go home. The host is 2001:db8::\u206042.</p>"},
                {"id": "two", "text": "For details contact help@example.org today. "
                                      "She go home. The host is ２００１：db8：：１."},
                {"id": "three", "text": "Ask a@example.org\u200bb@example.org for details."},
            ]
            source.write_text("".join(json.dumps(row) + "\n" for row in entries), encoding="utf-8")
            report = run(source, out, mode="english", audit_near=True, audit_corpus=True)
            self.assertEqual(report["masked_occurrences"], 6)
            self.assertEqual(report["duplicates"], {"exact": 1})
            self.assertTrue(verify_run(out, source=source)["replayed"])
            self.assertIn("[EMAIL][EMAIL]", (out / "clean.jsonl").read_text(encoding="utf-8"))
            queue = (out / "review.jsonl").read_bytes().splitlines()
            self.assertEqual(len(queue), 2)
            masked = "For details contact [EMAIL] today. She go home. The host is [IP]."
            for raw in queue:
                item = json.loads(raw)
                self.assertEqual(item["text"], "She go home.")
                self.assertEqual(masked[item["start"]:item["end"]], item["text"])
            for path in out.iterdir():
                text = path.read_text(encoding="utf-8")
                for value in ("summit", "desk", "example.org", "2001:db8", "２００１"):
                    self.assertNotIn(value, text)
