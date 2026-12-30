"""End-to-end checks through the public module entry point."""

import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


class CommandTests(unittest.TestCase):
    def test_cli_reports_decisions_and_refuses_overwrites(self):
        with TemporaryDirectory() as tmp:
            base = Path(tmp)
            source = base / "data.jsonl"
            out = base / "result"
            source.write_text(json.dumps({
                "id": "a", "html": "<nav>Menu</nav><main>One short sentence.</main>"
            }) + "\n", encoding="utf-8")
            cmd = [sys.executable, "-m", "klaryon", "filter", str(source), "--out", str(out)]
            result = subprocess.run(cmd, capture_output=True, text=True, check=True)
            self.assertEqual(json.loads(result.stdout)["written"], 1)
            self.assertEqual(json.loads((out / "clean.jsonl").read_text(encoding="utf-8"))["text"],
                             "One short sentence.")
            failure = subprocess.run(cmd, capture_output=True, text=True)
            self.assertEqual(failure.returncode, 1)
            self.assertNotIn("Traceback", failure.stderr)
