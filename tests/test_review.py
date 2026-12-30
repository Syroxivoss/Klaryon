"""Read-only review pages, audit alignment and source isolation."""

from base64 import b64encode
from contextlib import redirect_stderr, redirect_stdout
from hashlib import sha256
from html.parser import HTMLParser
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from klaryon.cli import main
from klaryon.integrity import file_info
from klaryon.pipeline import run
from klaryon.review import build_review
from klaryon.verify import verify_run


class Tags(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags = []

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))


def payload(path):
    content = path.read_text(encoding="utf-8")
    data = content.split('<script id="data" type="application/json">', 1)[1].split("</script>", 1)[0]
    return json.loads(data)


class ReviewTests(unittest.TestCase):
    def setUp(self):
        space = TemporaryDirectory()
        self.addCleanup(space.cleanup)
        self.root = Path(space.name)
        self.source = self.root / "input.jsonl"
        self.folder = self.root / "filtered"
        self.out = self.root / "views" / "Review.html"
        self.body = "Volunteers collected water samples at three stations near the old bridge last month."
        self.caption = "Water levels reached the third marker before dawn."
        self.bait = ("&lt;/script&gt;&lt;script&gt;alert(1)&lt;/script&gt; "
                     "&lt;img src='missing' onerror='alert(1)'&gt; &amp; Δ 🌊")
        rows = [
            ("html", "<nav>Locations</nav>"),
            ("html", f"<article><h1>River notes</h1><p>{self.body}</p>"
                     f"<figcaption>{self.caption}</figcaption></article>"),
            ("text", "She go home. " + self.body),
            ("text", f"{self.body} {self.body} Please keep these bottles in a cool place."),
            ("html", f"<aside><p>{self.bait} Ask person@example.org for details.</p></aside>"),
        ]
        self.source.write_text("".join(
            json.dumps({"id": f"private-doc-{i}", kind: text}, ensure_ascii=False) + "\n"
            for i, (kind, text) in enumerate(rows)
        ), encoding="utf-8")
        run(self.source, self.folder, mode="english", review_repeats=True, article_body=True,
            audit_corpus=True, audit_density=True)

    def test_page_maps_queue_to_input_positions_even_for_excluded_documents(self):
        before = {path: path.read_bytes() for path in self.folder.iterdir()}
        summary = build_review(self.folder, self.out)
        self.assertEqual(summary["shown"], 5)
        info = payload(self.out)
        self.assertEqual(info["totals"], summary)
        self.assertRegex(info["page"], r"^[0-9a-f]{64}$")
        rows = info["rows"]
        self.assertEqual([row["row"] for row in rows], [1, 2, 3, 4, 5])
        self.assertEqual([row["document"] for row in rows], [2, 2, 3, 4, 5])
        self.assertEqual([row["block"] for row in rows], [0, 2, 0, 0, 0])
        self.assertEqual([row["state"] for row in rows],
                         ["written", "written", "duplicate", "written", "empty"])
        self.assertEqual(rows[1]["text"], self.caption)
        self.assertEqual(rows[1]["reasons"], ["article_caption"])
        self.assertEqual(rows[2]["text"], "She go home.")
        self.assertEqual((rows[2]["start"], rows[2]["end"]), (0, len("She go home.")))
        self.assertEqual(rows[3]["source_start"], 0)
        self.assertEqual(rows[3]["source_end"], len(self.body))
        self.assertEqual(rows[3]["start"], len(self.body) + 1)
        self.assertEqual(before, {path: path.read_bytes() for path in self.folder.iterdir()})
        self.assertTrue(verify_run(self.folder, source=self.source)["verified"])

    def test_untrusted_source_stays_inert_and_scripts_are_pinned(self):
        build_review(self.folder, self.out)
        document = self.out.read_text(encoding="utf-8")
        tags = Tags()
        tags.feed(document)
        tags.close()
        self.assertFalse(any(tag in {"img", "iframe", "object", "embed", "link"} for tag, _ in tags.tags))
        self.assertFalse(any(field.startswith("on") or field == "src"
                             for _, attrs in tags.tags for field in attrs))
        self.assertEqual(sum(tag == "script" for tag, _ in tags.tags), 2)
        for tag in ("style", "script"):
            content = document.split(f"<{tag}>", 1)[1].split(f"</{tag}>", 1)[0]
            digest = b64encode(sha256(content.encode()).digest()).decode()
            self.assertIn(f"{tag}-src 'sha256-{digest}'", document)
        self.assertIn("default-src 'none'", document)
        self.assertIn("base-uri 'none'", document)
        for term in ("unsafe-inline", "unsafe-eval", "innerHTML", "localStorage",
                     "private-doc-", "person@example.org", "</script><script>", "<img "):
            self.assertNotIn(term, document)
        last = payload(self.out)["rows"][-1]
        self.assertIn("</script><script>alert(1)</script>", last["text"])
        self.assertIn("Δ 🌊", last["text"])
        self.assertIn("[EMAIL]", last["text"])

    def test_hide_text_removes_excerpts_and_preserves_the_queue_identity(self):
        build_review(self.folder, self.out)
        other = self.out.with_name("no-text.htm")
        build_review(self.folder, other, hide_text=True)
        page = other.read_text(encoding="utf-8")
        for term in ("River notes", self.body, self.caption, "She go home", "[EMAIL]"):
            self.assertNotIn(term, page)
        a, b = payload(self.out), payload(other)
        self.assertEqual(a["page"], b["page"])
        for row in a["rows"]:
            row.pop("text")
        self.assertEqual(a["rows"], b["rows"])

    def test_selection_and_next_start_use_review_row_numbers(self):
        seen = []
        start = 1
        keys = set()
        for i in range(3):
            path = self.root / f"view-{i}.html"
            report = build_review(self.folder, path, start=start, limit=2)
            start = report["next_start"]
            seen.extend(item["row"] for item in payload(path)["rows"])
            keys.add(payload(path)["page"])
        self.assertIsNone(start)
        self.assertEqual(seen, [1, 2, 3, 4, 5])
        self.assertEqual(len(keys), 3)
        report = build_review(self.folder, self.out, reason="subject_agreement")
        self.assertEqual((report["shown"], report["matching_rows"], report["review_rows"]), (1, 1, 5))
        self.assertEqual(payload(self.out)["rows"][0]["row"], 3)
        self.assertIsNone(report["next_start"])
        self.assertNotIn(self.caption, self.out.read_text(encoding="utf-8"))

    def test_clip_length_uses_characters_and_reports_truncation(self):
        text = "İstasyon 🌊 " * 300
        source = self.root / "code.html"
        source.write_text(f"<aside><pre>{text}</pre></aside>", encoding="utf-8")
        run(source, self.root / "long")
        result = build_review(self.root / "long", self.out)
        self.assertEqual((result["clipped"], result["shown"]), (1, 1))
        item = payload(self.out)["rows"][0]
        self.assertEqual(item["characters"], len(text))
        self.assertEqual(item["text"], text[:2400])

    def test_empty_queue_and_empty_selection(self):
        empty = self.root / "no-reviews"
        text = self.root / "test.txt"
        text.write_text(self.body, encoding="utf-8")
        run(text, empty)
        cases = [(empty, {}), (self.folder, {"start": 6}), (self.folder, {"reason": "article_bio"})]
        for i, (source, options) in enumerate(cases):
            out = self.root / f"empty{i}.html"
            info = build_review(source, out, **options)
            self.assertEqual(info["shown"], 0)
            self.assertIsNone(info["next_start"])
            self.assertEqual(payload(out)["rows"], [])

    def test_refuses_unsafe_output_and_invalid_limits(self):
        for options in ({"limit": 0}, {"limit": 501}, {"limit": True}, {"start": 0},
                        {"start": -1}, {"start": 2**53}, {"reason": "<img>"}, {"reason": "X"}):
            with self.assertRaises(ValueError):
                build_review(self.folder, self.out, **options)
        self.assertFalse(self.out.parent.exists())
        for path in (self.root / "raw.txt", self.folder / "view.html",
                     self.folder / "nested" / "index.html"):
            with self.assertRaises(ValueError):
                build_review(self.folder, path)
            self.assertFalse(path.exists())
        build_review(self.folder, self.out)
        saved = self.out.read_bytes()
        with self.assertRaises(FileExistsError):
            build_review(self.folder, self.out, limit=1)
        self.assertEqual(self.out.read_bytes(), saved)

    def test_bad_run_never_creates_a_report(self):
        with (self.folder / "review.jsonl").open("ab") as stream:
            stream.write(b"bad record")
        with self.assertRaisesRegex(ValueError, "review.jsonl"):
            build_review(self.folder, self.out)
        self.assertFalse(self.out.exists())

    def test_alignment_checks_cover_all_rows_after_the_selected_batch(self):
        original = self.folder / "review.jsonl"
        lines = original.read_bytes().splitlines()
        for mode in ("id", "index", "reason", "start", "text", "extra", "missing"):
            changed = list(map(json.loads, lines))
            if mode == "missing":
                changed.pop()
            elif mode == "extra":
                changed.append(changed[-1])
            else:
                changed[3][mode] = {"id": "wrong", "index": 44, "reason": ["other"],
                                    "start": 2, "text": "x"}[mode]
            original.write_text("".join(json.dumps(v) + "\n" for v in changed), encoding="utf-8")
            # Bypass manifest comparisons here to exercise the separate join check.
            target = {"review.jsonl": file_info(original),
                      "audit.jsonl": file_info(self.folder / "audit.jsonl")}
            with patch("klaryon.review.checked_run", return_value=({}, target)), self.assertRaises(ValueError):
                build_review(self.folder, self.out, limit=1, hide_text=True)
            self.assertFalse(self.out.exists())

    def test_cli_metadata_output_has_no_passages(self):
        args = ["review", str(self.folder), "--out", str(self.out), "--limit", "1",
                "--reason", "article_caption", "--start", "2", "--hide-text"]
        with redirect_stdout(StringIO()) as output:
            self.assertEqual(main(args), 0)
        report = json.loads(output.getvalue())
        self.assertEqual((report["shown"], report["start"], report["hide_text"]), (1, 2, True))
        self.assertNotIn("private-doc", output.getvalue())
        self.assertNotIn(self.caption, output.getvalue())
        with redirect_stderr(StringIO()) as error:
            self.assertEqual(main(args), 1)
        self.assertIn("new review page", error.getvalue())
