"""Verify completed runs and detect accidental edits without printing data."""

from contextlib import redirect_stderr, redirect_stdout
import gzip
from hashlib import sha256
from inspect import signature
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from klaryon.cli import main
from klaryon.integrity import OUTPUTS, file_info, update_record
from klaryon.pipeline import _write, run
from klaryon.verify import _options, verify_run


class VerificationTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.src = self.root / "input.jsonl"
        self.out = self.root / "run"
        self.summary = self.out / "summary.json"
        self.records = [
            {"id": "opaque-one", "source": "group", "text":
             "The private survey recorded twenty observations for the first sample at the station. "
             "She go home."},
            {"id": "opaque-two", "source": "group", "html":
             "<article><h1>Private survey</h1><p>The private survey recorded twenty "
             "observations for the first sample at the station.</p></article>"},
            {"id": "opaque-three", "html": "<nav>Discarded text</nav>"},
        ]
        self.write(self.records)

    def write(self, rows):
        self.src.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")

    def change(self, config):
        self.summary.write_text(json.dumps(config, ensure_ascii=False), encoding="utf-8")

    def test_file_checksums_and_replay_all_flags(self):
        policy = {k: True for k, param in signature(run).parameters.items() if param.default is False}
        # Use one of the two mutually exclusive formula policies in each mode.
        policy.update(mode="english", dedup="near", audit_english=False, review_math_sentences=False)
        summary = run(self.src, self.out, **policy)
        self.assertEqual(_options(summary), policy)
        self.assertEqual(summary["written"], 1)
        self.assertEqual(summary["duplicates"], {"exact": 1})
        self.assertEqual(summary["empty_after_filter"], 1)
        content = {p: p.read_bytes() for p in self.out.iterdir()}
        for name in OUTPUTS:
            data = content[self.out / name]
            self.assertEqual(summary["integrity"]["files"][name], {
                "bytes": len(data), "rows": len(data.splitlines()), "sha256": sha256(data).hexdigest(),
            })
        for with_source in (False, True):
            result = verify_run(self.out, source=self.src if with_source else None)
            self.assertEqual(result, {
                "verified": True, "checksums": True, "replayed": with_source,
                "input_checksum_verified": with_source, "documents": 3, "written": 1,
                "empty_after_filter": 1, "review_rows": 2,
            })
        self.assertEqual(content, {p: p.read_bytes() for p in self.out.iterdir()})

    def test_replay_all_audits_without_sentence_removal(self):
        policy = {k: True for k, param in signature(run).parameters.items() if param.default is False}
        policy.update(mode="combined", dedup="near", review_math_images=False)
        summary = run(self.src, self.out, **policy)
        self.assertEqual(_options(summary), policy)
        self.assertEqual(summary["english_audit"]["sentences"], 1)
        self.assertNotIn("english_rules", summary)
        self.assertTrue(verify_run(self.out, source=self.src)["replayed"])
        self.change({**summary, "mode": "english"})
        with self.assertRaisesRegex(ValueError, "Invalid summary"):
            verify_run(self.out)

    def test_empty_streams_and_every_mode(self):
        self.write([self.records[-1]])
        for mode in ("baseline", "combined", "english"):
            dest = self.root / mode
            run(self.src, dest, dedup="none", mode=mode)
            info = verify_run(dest, source=self.src)
            self.assertEqual((info["written"], info["review_rows"]), (0, 0))

    def test_text_edits_with_the_same_length_and_missing_files(self):
        run(self.src, self.out, mode="english", article_body=True)
        for name in OUTPUTS:
            path = self.out / name
            original = path.read_bytes()
            self.assertIn(b"opaque-", original)
            path.write_bytes(original.replace(b"opaque-", b"altered"))
            with self.assertRaisesRegex(ValueError, name):
                verify_run(self.out)
            path.unlink()
            with self.assertRaisesRegex(ValueError, name):
                verify_run(self.out)
            path.write_bytes(original)
        self.assertTrue(verify_run(self.out)["verified"])

    def test_stable_counts_options_and_source_are_covered(self):
        run(self.src, self.out)
        saved = json.loads(self.summary.read_bytes())
        for key, value in (("mode", "english"), ("dedup", "none"), ("review_noise", True),
                           ("masked_occurrences", 4), ("written", 0), ("documents", 21)):
            self.change({**saved, key: value})
            with self.subTest(key=key), self.assertRaises(ValueError):
                verify_run(self.out)
        for key, value in (("schema", True), ("schema", 2), ("source_sha256", "0" * 64),
                           ("checksum", "x"), ("files", {})):
            self.change({**saved, "integrity": {**saved["integrity"], key: value}})
            with self.subTest(key=key), self.assertRaises(ValueError):
                verify_run(self.out)
        self.change({**saved, "processing_seconds": 5.5})
        self.assertTrue(verify_run(self.out, source=self.src)["verified"])

    def test_input_identity_uses_parsed_fields_only(self):
        run(self.src, self.out)
        compressed = self.root / "copy.ndjson.gz"
        logical = "\r\n".join(json.dumps({**r, "ignored": 1}, sort_keys=True) for r in self.records)
        compressed.write_bytes(gzip.compress(logical.encode("utf-8-sig")))
        self.assertTrue(verify_run(self.out, source=compressed)["input_checksum_verified"])
        for rows in (
            [*self.records[:-1], {**self.records[-1], "html": "<nav>Different text</nav>"}],
            [{**self.records[0], "source": "other"}, *self.records[1:]],
            self.records[::-1],
        ):
            self.write(rows)
            with self.assertRaisesRegex(ValueError, "Parsed input records differ"):
                verify_run(self.out, source=self.src)

    def test_record_boundaries_are_unambiguous(self):
        a, b = sha256(), sha256()
        update_record(a, ("ab", "text", "c\x00", "d"))
        update_record(b, ("ab", "text", "c", "\x00d"))
        self.assertNotEqual(a.digest(), b.digest())

    def test_legacy_requires_source_and_reports_limited_verification(self):
        legacy = run(self.src, self.out, audit_near=True, review_repeats=True)
        del legacy["integrity"]
        self.change(legacy)
        with self.assertRaisesRegex(ValueError, "--source"):
            verify_run(self.out)
        result = verify_run(self.out, source=self.src)
        self.assertTrue(result["replayed"])
        self.assertFalse(result["input_checksum_verified"])
        self.assertFalse(result["checksums"])
        self.change({**legacy, "masked_occurrences": 99})
        with self.assertRaisesRegex(ValueError, "Replay differs in summary"):
            verify_run(self.out, source=self.src)
        self.change(legacy)
        (self.out / "clean.jsonl").write_bytes(b"edited")
        with self.assertRaisesRegex(ValueError, "Replay differs in clean"):
            verify_run(self.out, source=self.src)

    def test_different_compression_measurements_still_fail_strict_replay(self):
        self.write([{"id": "one", "text": "\n\n".join(
            f"The research team measured the samples at station {i} in the morning."
            for i in range(25))}])
        run(self.src, self.out, audit_density=True, mode="baseline")
        audit = json.loads((self.out / "audit.jsonl").read_bytes())
        self.assertIsNotNone(audit["density"]["compressed_fraction"])
        with patch("klaryon.density.zlib.compress", return_value=b"x"):
            self.assertTrue(verify_run(self.out)["verified"])
            with self.assertRaisesRegex(ValueError, "audit.jsonl.*zlib"):
                verify_run(self.out, source=self.src)

    def test_inconsistent_duplicate_counts_cannot_be_replayed(self):
        saved = run(self.src, self.out)
        for counts in (None, [], {"exact": True}, {"exact": -1}, {"near": 900}):
            self.change({**saved, "duplicates": counts})
            with self.assertRaisesRegex(ValueError, "Invalid summary"):
                verify_run(self.out, source=self.src)

    def test_malformed_metadata_fails_before_replay(self):
        run(self.src, self.out)
        with patch("klaryon.verify.run") as replay:
            for raw in (b"[]", b"{}", b'{"documents":1,"documents":2}', b"\xff",
                        b"[" * 1500 + b"]" * 1500, b" " * (1024 * 1024 + 1),
                        b'{"processing_seconds": NaN}'):
                self.summary.write_bytes(raw)
                with self.assertRaises(ValueError):
                    verify_run(self.out, source=self.src)
            replay.assert_not_called()

    def test_invalid_output_shape_cannot_publish(self):
        def write_extra(stream, row):
            _write(stream, row)
            if Path(stream.name).name == name:
                _write(stream, row)

        for name in OUTPUTS:
            with self.subTest(name=name), patch("klaryon.pipeline._write", side_effect=write_extra), \
                    self.assertRaisesRegex(ValueError, "row count"):
                run(self.src, self.out, mode="english", article_body=True)
            self.assertEqual(list(self.root.iterdir()), [self.src])

    def test_publish_reads_back_each_output_without_reopening_files(self):
        original = Path.open
        for corpus in (True, False):
            folder = self.root / str(corpus)
            seen = []

            def track(path, *args, **kwargs):
                if path.name in {*OUTPUTS, "pending.jsonl"}:
                    seen.append(path.name)
                return original(path, *args, **kwargs)

            with patch.object(Path, "open", track):
                summary = run(self.src, folder, mode="english", audit_corpus=corpus)
            self.assertCountEqual(seen, [*OUTPUTS] + (["pending.jsonl"] if corpus else []))
            for name in OUTPUTS:
                self.assertEqual(summary["integrity"]["files"][name], file_info(folder / name))

    def test_old_directory_and_files_are_not_followed_through_links(self):
        run(self.src, self.out)
        original = Path.is_symlink
        for path in (self.out, self.summary, *(self.out / name for name in OUTPUTS)):
            def is_link(file):
                return file == path or original(file)

            with patch.object(Path, "is_symlink", is_link), self.assertRaises(ValueError):
                verify_run(self.out)

    def test_checksum_across_fixed_read_boundaries(self):
        path = self.root / "larger"
        payload = b"x" * (1024 * 1024 - 1) + b"\n" + b"y" * (2 * 1024 * 1024) + b"\n"
        path.write_bytes(payload)
        self.assertEqual(file_info(path), {
            "rows": 2, "bytes": len(payload), "sha256": sha256(payload).hexdigest(),
        })

    def test_cli_report_redacts_ids_and_content_and_returns_failure(self):
        run(self.src, self.out)
        args = ["verify", str(self.out), "--source", str(self.src)]
        with redirect_stdout(StringIO()) as stdout:
            self.assertEqual(main(args), 0)
        self.assertTrue(json.loads(stdout.getvalue())["input_checksum_verified"])
        with (self.out / "audit.jsonl").open("ab") as stream:
            stream.write(b"opaque-one private")
        with redirect_stderr(StringIO()) as stderr:
            self.assertEqual(main(args), 1)
        self.assertIn("audit.jsonl", stderr.getvalue())
        for term in ("opaque-one", "private", str(self.src), "sha256"):
            self.assertNotIn(term, stdout.getvalue() + stderr.getvalue())
