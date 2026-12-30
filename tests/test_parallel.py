"""Parallel document filtering must leave all observable decisions in input order."""

from concurrent.futures.process import BrokenProcessPool
import gzip
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from klaryon.integrity import OUTPUTS, stable_summary
from klaryon import parallel
from klaryon.pipeline import run
from klaryon.verify import verify_run


class _Pool:
    """Hold completed results until the consumer asks for them."""

    def __init__(self, *, fail=False):
        self.fail = fail
        self.closed = False
        self.sizes = []
        self.payloads = []
        self.pending = 0
        self.chars = 0

    def submit(self, func, payload, options):
        self.payloads.append(payload)
        size = sum(len(text) for _, text in payload)
        self.pending += 1
        self.chars += size
        self.sizes.append((self.pending, self.chars))
        results = func(payload, options)

        class _Ready:
            def result(_):
                if self.fail:
                    raise BrokenProcessPool("unavailable")
                self.pending -= 1
                self.chars -= size
                return results

        return _Ready()

    def shutdown(self, wait, cancel_futures):
        self.closed = wait and cancel_futures


class BatchTests(unittest.TestCase):
    def test_batch_bounds_metadata_and_local_handling_of_bulk_records(self):
        sizes = [3] * 9 + [23, 12] + [2] * 15 + [0] * 12
        rows = [(f"id{i}", "text", "x" * n, f"source{i}") for i, n in enumerate(sizes)]
        pool = _Pool()
        with patch.object(parallel, "_new_pool", return_value=pool), \
                patch.object(parallel, "_BATCH_ROWS", 3), patch.object(parallel, "_BATCH_CHARS", 10), \
                patch.object(parallel, "_LOCAL_CHARS", 20), patch.object(parallel, "_PENDING_CHARS", 20), \
                parallel.DocumentFilter(2, {}) as worker:
            results = list(worker.process(iter(rows)))
        self.assertEqual([(doc, group, n) for doc, group, n, _ in results],
                         [(doc, group, len(text)) for doc, _, text, group in rows])
        self.assertEqual(len(results), len(rows))
        self.assertTrue(pool.closed)
        self.assertEqual(pool.pending, 0)
        self.assertEqual(max(count for count, _ in pool.sizes), 4)
        self.assertLessEqual(max(size for _, size in pool.sizes), 20)
        self.assertTrue(all(len(batch) <= 3 for batch in pool.payloads))
        self.assertEqual([x for batch in pool.payloads for x in batch],
                         [("text", "x" * n) for n in sizes if n <= 20])

    def test_local_mode_stays_lazy(self):
        def rows():
            yield ("first", "text", "A complete record.", "")
            self.fail("Consumed a second record")

        with patch.object(parallel, "_new_pool") as make, parallel.DocumentFilter(1, {}) as worker:
            self.assertEqual(next(worker.process(rows()))[0], "first")
            make.assert_not_called()


class WorkerTests(unittest.TestCase):
    def setUp(self):
        scratch = TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        self.source = self.root / "archive.jsonl.gz"
        self.target = self.root / "parallel"
        self.line = "Every visitor recorded the water level before leaving the station."
        prompt = "For more stories, subscribe to our newsletter today."
        self.rows = []
        for i in range(79):
            body = f"{self.line} The river had reached marker {i} by Wednesday."
            row = {"id": f"sample-{i}", "source": "group"}
            if i % 2:
                row["text"] = prompt + "\n\n" + body + " She go home."
            else:
                row["html"] = (f"<article><h1>Field notes</h1><p>{prompt}</p>"
                               f"<p>{body}</p><figcaption>Collection {i}.</figcaption></article>")
            self.rows.append(row)
        self.rows.append({**self.rows[0], "id": "last"})
        self.rows.extend([
            {"id": "email", "text": "Send observations to desk@example.org by Friday."},
            {"id": "code", "text": "~~~\n  a = 42\n~~~"},
            {"id": "noise", "text": "Page 2 of 7\n" + self.line},
        ])
        self.write()

    def write(self, suffix=""):
        content = "".join(json.dumps(row) + "\n" for row in self.rows) + suffix
        self.source.write_bytes(gzip.compress(content.encode("utf-8")))

    def test_two_pass_cli_matches_serial_bytes_with_every_audit(self):
        options = dict(mode="english", dedup="near", review_repeats=True, review_noise=True,
                       wrapped_prose=True, article_body=True, review_boilerplate=True,
                       audit_density=True, audit_coherence=True, audit_information=True,
                       audit_near=True, audit_corpus=True)
        prior = self.root / "serial"
        expected = run(self.source, prior, **options)
        flags = ["--" + key.replace("_", "-") for key, value in options.items() if value is True]
        process = subprocess.run([sys.executable, "-B", "-W", "error", "-m", "klaryon", "filter",
                                  str(self.source), "--out", str(self.target), "--workers", "2",
                                  "--mode", "english", "--dedup", "near", *flags],
                                 capture_output=True, check=True, timeout=90)
        self.assertEqual(process.stderr, b"")
        actual = json.loads(process.stdout)
        self.assertGreater(actual["boilerplate"]["templates"], 0)
        self.assertNotIn("workers", actual)
        self.assertEqual(stable_summary(actual), stable_summary(expected))
        self.assertEqual(actual["integrity"], expected["integrity"])
        for name in OUTPUTS:
            self.assertEqual((prior / name).read_bytes(), (self.target / name).read_bytes())
        audit = [json.loads(row) for row in (self.target / "audit.jsonl").read_bytes().splitlines()]
        self.assertEqual([row["id"] for row in audit], [r["id"] for r in self.rows])
        self.assertEqual(audit[79]["duplicate"]["of"], "sample-0")
        self.assertTrue(verify_run(self.target, source=self.source)["replayed"])

    def test_bad_worker_count_is_rejected_before_creating_directories(self):
        for count in (0, -1, True, 1.5, parallel.MAX_WORKERS + 1):
            with self.assertRaisesRegex(ValueError, "workers"):
                run(self.source, self.target / "run", workers=count)
        self.assertFalse(self.target.exists())

    def test_pending_batches_fail_closed_on_invalid_input_and_worker_failure(self):
        for suffix, message in [('invalid json\n', "Invalid JSONL"),
                                (json.dumps(self.rows[0]) + "\n", "Duplicate id"),
                                ("", "document worker")]:
            self.write(suffix)
            pool = _Pool(fail=not suffix)
            with patch.object(parallel, "_new_pool", return_value=pool):
                with self.assertRaisesRegex(ValueError, message):
                    run(self.source, self.target, workers=2, audit_corpus=True)
            self.assertTrue(pool.closed)
            self.assertTrue(pool.payloads)
            self.assertEqual(list(self.root.iterdir()), [self.source])

    def test_failed_input_during_real_pool_work_leaves_no_partial_run(self):
        self.write("{\n")
        with self.assertRaisesRegex(ValueError, "Invalid JSONL"):
            run(self.source, self.target, workers=2)
        self.assertEqual(list(self.root.iterdir()), [self.source])

    def test_group_pass_hash_includes_rows_without_a_source_key(self):
        first = [("key", "text", self.line, "group"), ("other", "text", "Previous.", "")]
        second = [first[0], ("other", "text", "Changed.", "")]
        pool = _Pool()
        with patch.object(parallel, "_new_pool", return_value=pool), \
                patch("klaryon.pipeline.sourced_records", side_effect=[first, second]):
            with self.assertRaisesRegex(ValueError, "changed between"):
                run(self.source, self.target, workers=2, review_boilerplate=True)
        self.assertEqual(pool.payloads[0], [("text", self.line)])
        self.assertEqual(len(pool.payloads), 2)
        self.assertTrue(pool.closed)
        self.assertEqual(list(self.root.iterdir()), [self.source])
