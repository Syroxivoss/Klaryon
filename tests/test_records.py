"""Local input formats and failure atomicity. No external fixtures."""

import csv
import gzip
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from klaryon.pipeline import run
from klaryon.records import records


class RecordTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def write(self, suffix, raw):
        path = self.root / ("sample" + suffix)
        path.write_bytes(raw)
        return path

    def test_markdown_html_and_ndjson_with_and_without_gzip(self):
        cases = [
            (".md", "# Title\n\nBody.", ("1", "text", "# Title\n\nBody.")),
            (".markdown", "Café.", ("1", "text", "Café.")),
            (".HTM", "<p>Text.</p>", ("1", "html", "<p>Text.</p>")),
            (".ndjson", '{"id":"a","text":"Café."}\n', ("a", "text", "Café.")),
        ]
        for suffix, text, expected in cases:
            data = text.encode("utf-8-sig")
            for ext, raw in ((suffix, data), (suffix + ".gz", gzip.compress(data))):
                with self.subTest(ext=ext):
                    self.assertEqual(list(records(self.write(ext, raw))), [expected])

    def test_delimited_columns_escaped_quotes_and_multiline_fields(self):
        data = 'ignored,text,id\r\nprivate,"First, ""quoted"" line.\r\nNext line.",a\r\n\r\nx,End.,b\r\n'
        source = self.write(".csv", data.encode("utf-8-sig"))
        self.assertEqual(list(records(source)), [
            ("a", "text", 'First, "quoted" line.\r\nNext line.'), ("b", "text", "End."),
        ])
        html = "<article><p>The archive reopened its reading room on Friday morning.</p></article>"
        raw = f"id\thtml\tignored\nc\t{html}\tprivate\n".encode()
        source = self.write(".tsv.gz", gzip.compress(raw))
        output = self.root / "run"
        run(source, output)
        self.assertEqual(json.loads((output / "clean.jsonl").read_bytes()),
                         {"id": "c", "text": "The archive reopened its reading room on Friday morning."})
        for path in output.iterdir():
            self.assertNotIn(b"private", path.read_bytes())

    def test_rejects_ambiguous_headers_invalid_ids_and_ragged_rows(self):
        for row in ("", "id\n", "id,id,text\n", "id,text,html\n", "id,,text\n",
                    "id,text\n  ,private\n", "id,text\nprivate\n", "id,text\na,b,private\n",
                    'id,text\na,"private', "id,text\n" + "a" * 257 + ",private\n"):
            with self.subTest(length=len(row)), self.assertRaises(ValueError) as caught:
                list(records(self.write(".csv", row.encode())))
            self.assertNotIn("private", str(caught.exception))

    def test_delimited_errors_report_the_failing_physical_line(self):
        cases = (
            (b'a,"private"broken\n', 2),
            (b'a,"first\nprivate', 3),
            (b'a,"first\nprivate\xff"\n', 3),
        )
        for row, line in cases:
            source = self.write(".csv", b"id,text\n" + row)
            with self.subTest(row=row):
                with self.assertRaisesRegex(ValueError, f"near line {line}$") as caught:
                    list(records(source))
                self.assertNotIn("private", str(caught.exception))

    def test_long_field_restores_csv_setting_on_return_and_failure(self):
        previous = csv.field_size_limit()
        text = "a" * 150_000
        raw = f'id,text\na,{text}\nb,"unterminated'.encode()
        stream = records(self.write(".csv", raw))
        self.addCleanup(stream.close)
        self.assertEqual(next(stream), ("a", "text", text))
        self.assertEqual(csv.field_size_limit(), previous)
        with self.assertRaises(ValueError):
            next(stream)
        self.assertEqual(csv.field_size_limit(), previous)

    def test_multiline_budget_counts_all_bytes_and_resets_between_rows(self):
        with patch("klaryon.records._LIMIT", 16):
            valid = b'id,text\na,"12345\n6789"\nb,"12345\n6789"\n'
            self.assertEqual(len(list(records(self.write(".csv", valid)))), 2)
            invalid = b'id,text\na,"12345\n67890123"\n'
            with self.assertRaisesRegex(ValueError, "exceeds"):
                list(records(self.write(".csv.gz", gzip.compress(invalid))))

    def test_limits_apply_after_decompression(self):
        with patch("klaryon.records._LIMIT", 256):
            payload = gzip.compress(b"x" * 257)
            for suffix in (".md.gz", ".jsonl.gz", ".csv.gz"):
                with self.subTest(suffix=suffix), self.assertRaisesRegex(ValueError, "exceeds"):
                    list(records(self.write(suffix, payload)))

    def test_corrupt_gzip_never_publishes_partial_output(self):
        valid = gzip.compress(b'{"id":"a","text":"The library opens tomorrow."}\n')
        for payload in (b"", b"private", valid[:-4], valid + b"private"):
            source = self.write(".jsonl.gz", payload)
            out = self.root / "run"
            with self.assertRaisesRegex(ValueError, "gzip") as caught:
                run(source, out)
            self.assertNotIn("private", str(caught.exception))
            self.assertFalse(out.exists())
            self.assertEqual(source.read_bytes(), payload)
            self.assertEqual(list(self.root.iterdir()), [source])

    def test_json_integrity_checks_apply_to_compressed_alias(self):
        for raw in (b'{"id":"a","id":"b","text":"private"}',
                    b'{"id":"a","text":"\\ud800"}', b'{"id":"\\ud800","text":"private"}'):
            with self.assertRaisesRegex(ValueError, "Invalid JSONL") as caught:
                list(records(self.write(".ndjson.gz", gzip.compress(raw))))
            self.assertNotIn("private", str(caught.exception))

    def test_json_bom_only_at_file_start_even_with_blank_first_line(self):
        bom = b"\xef\xbb\xbf"
        row = b'{"id":"a","text":"Example."}\n'
        source = self.write(".jsonl", bom + b"  \r\n" + row)
        self.assertEqual(list(records(source)), [("a", "text", "Example.")])
        source = self.write(".jsonl", row + bom + b'{"id":"b","text":"Second."}\n')
        with self.assertRaisesRegex(ValueError, "Invalid JSONL on line 2"):
            list(records(source))

    def test_nonstandard_json_numbers_abort_publication_even_in_metadata(self):
        first = b'{"id":"a","text":"The library opens tomorrow."}\n'
        for value in (b"NaN", b"Infinity", b"-Infinity"):
            second = b'{"id":"b","text":"private","metadata":[' + value + b']}\n'
            source = self.write(".ndjson.gz", gzip.compress(first + second))
            out = self.root / value.decode("ascii")
            with self.subTest(value=value):
                with self.assertRaisesRegex(ValueError, "Invalid JSONL on line 2") as caught:
                    run(source, out, audit_corpus=True)
                self.assertNotIn("private", str(caught.exception))
                self.assertEqual(list(self.root.iterdir()), [source])
