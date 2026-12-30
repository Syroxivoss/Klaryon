"""An audit-only compression difference is informative and still fails strict replay."""

from contextlib import redirect_stderr, redirect_stdout
from dataclasses import replace
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from klaryon.cli import main
from klaryon.density import inspect_density
from klaryon.integrity import file_info
from klaryon.pipeline import run
from klaryon.verify import _compression_changes, verify_run


class CompressionReplayTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.source = self.root / "input.jsonl"
        self.out = self.root / "run"
        rows = [
            {"id": "private-one", "text": "A short statement about the changing conditions."},
            {"id": 'private"two', "text": "\n\n".join(
                f"The private expedition returned to the mountain station at dawn on day {i}."
                for i in range(19))},
            {"id": "private-three", "text": "\n\n".join(
                f"The field notebook listed the plants collected in area {i} on the island."
                for i in range(21))},
        ]
        self.source.write_text("".join(json.dumps(x) + "\n" for x in rows), encoding="utf-8")

    def test_only_ratios_change_in_two_records(self):
        run(self.source, self.out, audit_density=True, audit_corpus=True)
        previous = {p: p.read_bytes() for p in self.out.iterdir()}
        with patch("klaryon.density.zlib.compress", return_value=b"simulated"):
            with redirect_stdout(StringIO()) as stdout, redirect_stderr(StringIO()) as stderr:
                self.assertEqual(main(["verify", str(self.out), "--source", str(self.source)]), 1)
            self.assertEqual(stdout.getvalue(), "")
            self.assertIn("Only density.compressed_fraction changed in 2 rows", stderr.getvalue())
            self.assertIn("Clean and review files match", stderr.getvalue())
            for secret in ("private", "expedition", str(self.source), str(self.out), "sha256"):
                self.assertNotIn(secret, stderr.getvalue())
        self.assertEqual(previous, {p: p.read_bytes() for p in self.out.iterdir()})
        self.assertTrue(verify_run(self.out, source=self.source)["replayed"])

    def test_other_audit_change_suppresses_the_compression_hint(self):
        def different(text):
            density = inspect_density(text)
            if density.compressed_fraction is None:
                return density
            return replace(density, compressed_fraction=0.5, words=density.words + 1)

        run(self.source, self.out, audit_density=True)
        with patch("klaryon.pipeline.inspect_density", side_effect=different):
            with self.assertRaisesRegex(ValueError, r"^Replay differs in audit\.jsonl$"):
                verify_run(self.out, source=self.source)

    def test_legacy_run_cannot_establish_a_verified_input(self):
        saved = run(self.source, self.out, audit_density=True)
        del saved["integrity"]
        (self.out / "summary.json").write_text(json.dumps(saved), encoding="utf-8")
        with patch("klaryon.density.zlib.compress", return_value=b"simulated"):
            with self.assertRaisesRegex(ValueError, r"^Replay differs in audit\.jsonl$"):
                verify_run(self.out, source=self.source)

    def test_check_the_exact_bytes_on_both_sides(self):
        before = self.root / "before"
        after = self.root / "after"
        row = b'{"density":{"compressed_fraction":0.5},"count":1}\n'
        change = row.replace(b"0.5", b"0.25")
        before.write_bytes(row)
        after.write_bytes(change)

        def changes():
            return _compression_changes(before, after, file_info(before), file_info(after))

        self.assertEqual(changes(), 1)
        for extra in (
            b"", b"{", change * 2, b"[]\n", b'{"density":null}\n', change.replace(b"1}", b"true}"),
            change.replace(b"1}", b"1.0}"), change.replace(b":1", b": 1"),
            change.replace(b"0.25", b"0.250"), change.replace(b"\n", b"\r\n"),
            change.replace(b"0.25", b"null"), change.replace(b"0.25", b"false"),
            change.replace(b"0.25", b"0.0"), change.replace(b"0.25", b"1e999"),
            change.replace(b"0.25", b"-0.5"), change.replace(b"0.25", b'"0.25"'),
            change.replace(b"0.25", b'0.25,"compressed_fraction":0.25'),
            b'{"count":1,"density":{"compressed_fraction":0.25}}\n',
        ):
            with self.subTest(extra=extra):
                before.write_bytes(row)
                after.write_bytes(extra)
                self.assertEqual(changes(), 0)
                before.write_bytes(extra)
                after.write_bytes(row)
                self.assertEqual(changes(), 0)
