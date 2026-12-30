"""Check final directory moves independently of document processing."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import call, patch

from klaryon.pipeline import run


def busy(code):
    error = PermissionError("Run folder is busy")
    error.winerror = code
    return error


class OutputPublicationTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        self.source = self.root / "input.txt"
        self.source.write_text(
            "The volunteers collected the old notes and gave the papers to the museum.",
            encoding="utf-8",
        )
        self.destination = self.root / "output"

    def assert_clean(self):
        self.assertFalse(list(self.root.glob(".klaryon-*")))

    def test_retry_same_completed_run(self):
        original = Path.rename
        attempts = []

        def rename(stage, target):
            self.assertEqual(target, self.destination)
            self.assertFalse(target.exists())
            files = {file.name: file.read_bytes() for file in stage.iterdir()}
            self.assertIn("summary.json", files)
            if attempts:
                self.assertEqual(attempts[0], (stage, files))
            attempts.append((stage, files))
            if len(attempts) <= 3:
                raise busy((5, 32, 33)[len(attempts) - 1])
            return original(stage, target)

        with patch.object(Path, "rename", rename), patch("klaryon.pipeline.sleep") as wait:
            summary = run(self.source, self.destination)
        self.assertEqual(len(attempts), 4)
        self.assertEqual(wait.call_args_list, [call(0.01), call(0.02), call(0.04)])
        self.assertEqual(json.loads(attempts[0][1]["summary.json"]), summary)
        self.assertEqual(summary["written"], 1)
        self.assertEqual({file.name: file.read_bytes() for file in self.destination.iterdir()},
                         attempts[0][1])
        self.assert_clean()

    def test_persistent_denial_stops_and_preserves_last_error(self):
        errors = [busy(5) for _ in range(6)]
        with patch.object(Path, "rename", side_effect=errors) as rename, \
                patch("klaryon.pipeline.sleep") as wait:
            with self.assertRaises(PermissionError) as caught:
                run(self.source, self.destination)
        self.assertIs(caught.exception, errors[-1])
        self.assertEqual(rename.call_count, 6)
        self.assertEqual(wait.call_count, 5)
        self.assertAlmostEqual(sum(entry.args[0] for entry in wait.call_args_list), 0.31)
        self.assertFalse(self.destination.exists())
        self.assert_clean()

    def test_other_errors_propagate_immediately(self):
        for error in (PermissionError(13, "Denied"), FileExistsError(), OSError(),
                      busy(3), busy(17), busy(80), busy(183)):
            with self.subTest(error=error), patch.object(Path, "rename", side_effect=error), \
                    patch("klaryon.pipeline.sleep") as wait:
                with self.assertRaises(OSError) as caught:
                    run(self.source, self.destination)
                self.assertIs(caught.exception, error)
                wait.assert_not_called()
                self.assertFalse(self.destination.exists())
                self.assert_clean()

    def test_destination_appearing_between_attempts_is_preserved(self):
        def publish_another_run(_delay):
            self.destination.mkdir()
            (self.destination / "keep").write_bytes(b"other run")

        with patch.object(Path, "rename", side_effect=busy(5)) as rename, \
                patch("klaryon.pipeline.sleep", side_effect=publish_another_run):
            with self.assertRaises(FileExistsError):
                run(self.source, self.destination)
        rename.assert_called_once()
        self.assertEqual(list(self.destination.iterdir()), [self.destination / "keep"])
        self.assertEqual((self.destination / "keep").read_bytes(), b"other run")
        self.assert_clean()

    def test_link_appearing_between_attempts_is_rejected(self):
        original = Path.is_symlink
        linked = False

        def link_seen(path):
            if path == self.destination:
                return linked
            return original(path)

        def create_link(_delay):
            nonlocal linked
            linked = True

        with patch.object(Path, "rename", side_effect=busy(32)) as rename, \
                patch.object(Path, "is_symlink", link_seen), \
                patch("klaryon.pipeline.sleep", side_effect=create_link):
            with self.assertRaises(FileExistsError):
                run(self.source, self.destination)
        rename.assert_called_once()
        self.assert_clean()

    def test_invalid_input_never_reaches_publication(self):
        source = self.root / "invalid.jsonl"
        source.write_bytes(b'{"id":"a","text":"Valid line."}\n{not json}\n')
        with patch.object(Path, "rename") as rename, patch("klaryon.pipeline.sleep") as wait:
            with self.assertRaises(ValueError):
                run(source, self.destination)
        rename.assert_not_called()
        wait.assert_not_called()
        self.assertFalse(self.destination.exists())
        self.assert_clean()
