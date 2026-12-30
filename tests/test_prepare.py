"""Exercise offline fixture verification with small, temporary ZIP files."""

from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from experiments import prepare as dataset


class PrepareTests(unittest.TestCase):
    def setUp(self):
        sandbox = TemporaryDirectory()
        self.addCleanup(sandbox.cleanup)
        root = Path(sandbox.name)
        self.archive = root / "fixture.zip"
        self.out = root / "data"
        self.page = "html/" + "a" * 64 + ".html.gz"
        self.members = {
            self.page: b"placeholder",
            "output/trafilatura.json": b'{"test": "prediction"}',
            "ground-truth.json": b"{}",
            "LICENSE": b"fixture",
        }
        digest = sha256()
        for name, data in sorted(self.members.items()):
            digest.update(name.encode() + b"\x00" + sha256(data).digest())
        self.expected = digest.hexdigest()
        with ZipFile(self.archive, "w") as z:
            for name, data in self.members.items():
                z.writestr(dataset._PREFIX + name, data)
            z.writestr(dataset._PREFIX + "html/../../other.html.gz", b"unused")
            z.writestr(dataset._PREFIX + "evaluate.py", b"unused")

    def test_import_is_idempotent_and_only_selects_inputs(self):
        with patch.object(dataset, "DIGEST", self.expected):
            for _ in range(2):
                self.assertEqual(dataset.prepare(self.out, self.archive), self.out)
        actual = {p.relative_to(self.out).as_posix() for p in self.out.rglob("*") if p.is_file()}
        self.assertEqual(actual, {self.page, "ground-truth.json", "LICENSE", "trafilatura.json"})
        self.assertEqual((self.out / "trafilatura.json").read_bytes(),
                         self.members["output/trafilatura.json"])

    def test_wrong_digest_writes_nothing(self):
        with self.assertRaisesRegex(ValueError, "digest"):
            dataset.prepare(self.out, self.archive)
        self.assertFalse(self.out.exists())

    def test_existing_data_left_intact(self):
        self.out.mkdir()
        original = self.out / "ground-truth.json"
        original.write_bytes(b"existing")
        with patch.object(dataset, "DIGEST", self.expected):
            with self.assertRaises(FileExistsError):
                dataset.prepare(self.out, self.archive)
        self.assertEqual(list(self.out.iterdir()), [original])
        self.assertEqual(original.read_bytes(), b"existing")

    def test_size_limits(self):
        for limit in ("_MAX_ARCHIVE", "_MAX_CONTENT"):
            with self.subTest(limit=limit), patch.object(dataset, limit, 4):
                with self.assertRaises(ValueError):
                    dataset.prepare(self.out, self.archive)
                self.assertFalse(self.out.exists())


if __name__ == "__main__":
    unittest.main()
