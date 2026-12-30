"""The Klaryon mark, the source fingerprint and the attribution notice."""

import contextlib
import io
import shutil
import tempfile
import unittest
from pathlib import Path

from klaryon import __version__
from klaryon.cli import main
from klaryon.signature import MARK, NOTICE, about, fingerprint

ROOT = Path(__file__).resolve().parent.parent
PACKAGE = ROOT / "klaryon"


class MarkTest(unittest.TestCase):
    def test_mark_is_plain_ascii_and_fits_a_narrow_terminal(self):
        MARK.encode("ascii")
        self.assertLessEqual(max(map(len, MARK.splitlines())), 72)
        self.assertIn("K  L  A  R  Y  O  N", MARK)

    def test_rays_leave_the_prism_at_one_column(self):
        rays = [line for line in MARK.splitlines() if line.endswith("_")]
        self.assertEqual(len(rays), 3)
        self.assertEqual(len({len(line) for line in rays}), 1)

    def test_about_command_prints_mark_version_and_fingerprint(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(main(["about"]), 0)
        text = out.getvalue()
        self.assertIn(MARK.strip("\n"), text)
        self.assertIn(__version__, text)
        self.assertIn(fingerprint(), text)
        self.assertIn(NOTICE, text)
        self.assertEqual(text, about())


class FingerprintTest(unittest.TestCase):
    def copy(self, target: Path) -> Path:
        package = target / "klaryon"
        shutil.copytree(PACKAGE, package, ignore=shutil.ignore_patterns("__pycache__"))
        return package

    def test_fingerprint_ignores_location_and_line_endings(self):
        with tempfile.TemporaryDirectory() as temp:
            package = self.copy(Path(temp))
            self.assertEqual(fingerprint(package), fingerprint())
            path = package / "signature.py"
            path.write_bytes(path.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
            self.assertEqual(fingerprint(package), fingerprint())

    def test_any_change_to_a_rule_changes_the_fingerprint(self):
        with tempfile.TemporaryDirectory() as temp:
            package = self.copy(Path(temp))
            path = package / "quality.py"
            path.write_bytes(path.read_bytes() + b"\n# changed\n")
            self.assertNotEqual(fingerprint(package), fingerprint())
            (package / "extra.py").write_text("", encoding="utf-8")
            path.write_bytes((PACKAGE / "quality.py").read_bytes())
            self.assertNotEqual(fingerprint(package), fingerprint())


class NoticeTest(unittest.TestCase):
    def test_notice_carries_attribution_and_ships_with_the_package(self):
        notice = (ROOT / "NOTICE").read_text(encoding="utf-8")
        self.assertIn("Copyright 2026 Klaryon Contributors", notice)
        self.assertIn("section 4(d)", notice)
        self.assertIn(MARK.strip("\n"), notice)
        self.assertIn('license-files = ["LICENSE", "NOTICE"]', (ROOT / "pyproject.toml").read_text(encoding="utf-8"))

    def test_readme_opens_with_the_mark(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertTrue(readme.startswith("# Klaryon\n\n```text" + MARK.rstrip("\n") + "\n```"))


if __name__ == "__main__":
    unittest.main()
