"""The portable CLI archive must run outside the checkout with no installed dependencies."""

from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import tomllib
import unittest
from zipfile import ZipFile

import klaryon
from tools.build_zipapp import _MODULES, _archive, build


_ROOT = Path(__file__).resolve().parents[1]


class PortableTests(unittest.TestCase):
    def setUp(self):
        scratch = TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.folder = Path(scratch.name)
        self.app = self.folder / "private build" / "Klaryon.pyz"

    def launch(self, *args):
        command = [sys.executable, "-I", "-S", "-B", "-W", "error", *args]
        result = subprocess.run(command, cwd=self.folder, capture_output=True, timeout=60)
        self.assertEqual(result.returncode, 0, result.stderr.decode(errors="replace"))
        return result.stdout.decode("utf-8").strip()

    def test_module_list_matches_the_package_before_launch(self):
        # Name any missing module even if its absence breaks CLI startup.
        modules = {path.stem for path in (_ROOT / "klaryon").glob("*.py")}
        self.assertCountEqual(_MODULES, modules)

    def test_version_and_reproducible_runtime_files(self):
        project = tomllib.loads((_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
        self.assertEqual(klaryon.__version__, project["project"]["version"])
        self.assertEqual(project["project"]["dependencies"], [])
        self.assertIn("Private :: Do Not Upload", project["project"]["classifiers"])
        self.assertEqual(project["project"]["license"], "Apache-2.0")
        self.assertEqual(project["project"]["license-files"], ["LICENSE", "NOTICE"])
        rust = tomllib.loads((_ROOT / "native" / "phrase_windows" / "Cargo.toml").read_text(encoding="utf-8"))
        self.assertEqual(rust["package"]["license"], "Apache-2.0")
        self.assertFalse(rust["package"]["publish"])
        license_text = (_ROOT / "LICENSE").read_text(encoding="utf-8")
        self.assertEqual(sha256(license_text.encode("utf-8")).hexdigest(),
                         "cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30")
        result = build(self.app)
        self.assertEqual(result["bytes"], self.app.stat().st_size)
        self.assertEqual(result["sha256"], sha256(self.app.read_bytes()).hexdigest())
        self.assertEqual(self.launch(self.app, "--version"), f"klaryon {klaryon.__version__}")
        # The archive reports the same source fingerprint as the checkout.
        from klaryon.signature import fingerprint
        self.assertIn(fingerprint(), self.launch(self.app, "about"))
        other = self.folder / "second.pyz"
        output = self.launch(_ROOT / "tools" / "build_zipapp.py", "--out", other)
        self.assertIn(result["sha256"], output)
        self.assertEqual(self.app.read_bytes(), other.read_bytes())
        with ZipFile(other) as z:
            self.assertIsNone(z.testzip())
            runtime = {"klaryon/" + p.name for p in (_ROOT / "klaryon").glob("*.py")}
            data = project["tool"]["setuptools"]["package-data"]["klaryon"]
            expected = runtime | {"klaryon/" + name for name in data} | {"__main__.py", "LICENSE", "NOTICE"}
            self.assertEqual(z.namelist(), sorted(expected))
            self.assertEqual(set(data), {"review.html", "preview.html", "report.html", "sample.html"})
            for name in expected - {"__main__.py"}:
                self.assertEqual(z.read(name), (_ROOT / name).read_text(encoding="utf-8").encode())

    def test_ignore_unlisted_files_and_require_complete_package(self):
        source = self.folder / "source"
        root = _ROOT / "klaryon"
        source.mkdir()
        for item in root.iterdir():
            if item.suffix in {".py", ".html"} and item.is_file():
                shutil.copyfile(item, source / item.name)
        for item in ("input.html", "private.py", "notes.jsonl", "model.bin"):
            (source / item).write_bytes(b"unlisted")
        self.assertEqual(_archive(root), _archive(source))
        old = source / "preview.html"
        old.write_bytes(old.read_text(encoding="utf-8").replace("\n", "\r\n").encode())
        self.assertEqual(_archive(root), _archive(source))
        old.unlink()
        with self.assertRaisesRegex(ValueError, "preview.html"):
            _archive(source)

    def test_never_replace_an_archive_or_write_to_another_extension(self):
        other = self.folder / "page.html"
        with self.assertRaises(ValueError):
            build(other)
        self.assertFalse(other.exists())
        self.app.parent.mkdir()
        self.app.write_bytes(b"existing")
        with self.assertRaises(FileExistsError):
            build(self.app)
        self.assertEqual(self.app.read_bytes(), b"existing")

    def test_workers_replay_and_all_offline_pages(self):
        build(self.app)
        page = self.folder / "example.html"
        page.write_text("<article><p>We tested <math><mfrac><mn>1</mn><mn>2</mn></mfrac></math> "
                        "of the samples. She go home.</p><aside>Check this extra information.</aside>"
                        "</article>", encoding="utf-8")
        out = self.folder / "run"
        options = ("--preserve-math", "--audit-english", "--article-body")
        stats = json.loads(self.launch(self.app, "filter", page, "--out", out, "--workers", "2", *options))
        self.assertEqual(stats["english_audit"]["sentences"], 1)
        self.assertIn("(1)/(2)", json.loads((out / "clean.jsonl").read_bytes())["text"])
        self.assertTrue(json.loads(self.launch(self.app, "verify", out, "--source", page))["replayed"])
        for cmd in ("preview", "report", "review"):
            target = self.folder / (cmd + ".html")
            args = (page, *options) if cmd == "preview" else (out,)
            self.launch(self.app, cmd, *args, "--out", target)
            html = target.read_text(encoding="utf-8")
            self.assertIn("Content-Security-Policy", html)
            self.assertNotIn("{{payload}}", html)
            self.assertNotIn("{{style-hash}}", html)
            if cmd == "report":
                self.assertNotIn("samples", html)
