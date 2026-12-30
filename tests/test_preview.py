"""Private single-document preview checks with invented records only."""

from base64 import b64encode
from contextlib import redirect_stderr, redirect_stdout
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
import unittest

from klaryon import filter_document
from klaryon.cli import main
from klaryon.preview import build_preview


def payload(page):
    raw = page.read_text(encoding="utf-8")
    return json.loads(raw.split('<script type="application/json" id="data">', 1)[1]
                      .split('</script>', 1)[0])


def reconstruct(rows):
    return "\n\n".join(
        part for row in rows if (part := row["text"] if row["action"] == "keep"
                                 else row.get("retained", ""))
    )


class PreviewTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.source = self.root / "input.jsonl"
        self.page = self.root / "private" / "preview.html"
        self.article = (
            "<nav>Old menu</nav><article><p>🌕 The moon rose. She often go home. "
            "The street was quiet.</p><p>Write to test@example.org for information.</p>"
            "<p>She go home.</p></article><footer>Old menu</footer>"
        )
        records = [
            {"id": "one", "text": "This is the previous document."},
            {"id": "private-identifier", "source": "sensitive-source", "html": self.article},
        ]
        self.source.write_text("\n".join(json.dumps(x) for x in records) + "\n",
                               encoding="utf-8")

    def test_matches_python_result_without_earlier_records_or_identifiers(self):
        before = self.source.read_bytes()
        totals = build_preview(self.source, self.page, record=2, mode="english")
        expected = filter_document(self.article, input_format="html", mode="english")
        data = payload(self.page)
        self.assertEqual(data["totals"], totals)
        self.assertEqual(totals["actions"], {"keep": 1, "partial": 1, "drop": 2, "review": 1})
        self.assertEqual(totals["masked_occurrences"], 1)
        self.assertEqual(totals["reviewed_sentences"], 2)
        self.assertEqual(totals["clean_characters"], len(expected.text))
        self.assertEqual(reconstruct(data["rows"]), expected.text)
        row = data["rows"][1]
        span, = row["spans"]
        self.assertEqual(row["text"][span["start"]:span["end"]], "She often go home.")
        raw = self.page.read_text(encoding="utf-8")
        for private in ("previous document", "private-identifier", "sensitive-source", "test@example.org"):
            self.assertNotIn(private, raw)
        self.assertIn("[EMAIL]", raw)
        self.assertEqual(before, self.source.read_bytes())

    def test_hide_text_removes_both_extracted_and_retained_text_from_markup(self):
        totals = build_preview(self.source, self.page, record=2, mode="english", hide_text=True)
        self.assertTrue(totals["hide_text"])
        raw = self.page.read_text(encoding="utf-8")
        for private in ("private-identifier", "sensitive-source", "street was quiet", "Old menu",
                        "She often", "moon rose", "Write to", "She go", "[EMAIL]"):
            self.assertNotIn(private, raw)
        for row in payload(self.page)["rows"]:
            self.assertNotIn("text", row)
            self.assertNotIn("retained", row)
        self.assertIn("subject_agreement", raw)

    def test_hostile_text_remains_data_and_only_trusted_resources_match_hashes(self):
        text = '<p>Escaped &lt;/script&gt;&lt;img src=x&gt; &amp; {{payload}}.</p>'
        self.source.write_text(json.dumps({"id": "secret", "html": text}), encoding="utf-8")
        build_preview(self.source, self.page)
        raw = self.page.read_text(encoding="utf-8")
        self.assertEqual(raw.count("</script>"), 2)
        self.assertNotIn("<img", raw)
        self.assertNotIn("innerHTML", raw)
        self.assertIn("default-src 'none'", raw)
        self.assertEqual(payload(self.page)["rows"][0]["text"], "Escaped </script><img src=x> & {{payload}}.")
        for tag in ("style", "script"):
            body = re.search(f"<{tag}>(.*?)</{tag}>", raw, re.S)[1]
            mark = b64encode(sha256(body.encode()).digest()).decode()
            self.assertIn(f"{tag}-src 'sha256-{mark}'", raw)

    def test_no_output_on_bad_record_or_conflicting_options(self):
        for value in (True, 0, -2, 1.5, 3, 2**53):
            with self.subTest(record=value), self.assertRaisesRegex(ValueError, "record"):
                build_preview(self.source, self.page, record=value)
        with self.assertRaisesRegex(ValueError, "Article body"):
            build_preview(self.source, self.page, record=2, mode="baseline", article_body=True)
        with self.assertRaisesRegex(ValueError, "boolean"):
            build_preview(self.source, self.page, hide_text="false")
        with self.assertRaisesRegex(ValueError, "input file"):
            build_preview(self.root, self.page)
        self.assertFalse(self.page.exists())

    def test_new_output_only_and_no_partial_preview_after_a_read_error(self):
        self.source.write_bytes(b"invalid\n")
        with self.assertRaisesRegex(ValueError, "JSONL"):
            build_preview(self.source, self.page)
        self.assertFalse(self.page.exists())
        out = self.root / "used.htm"
        out.write_text("preserve", encoding="utf-8")
        with self.assertRaises(FileExistsError):
            build_preview(self.source, out)
        self.assertEqual(out.read_bytes(), b"preserve")
        with self.assertRaisesRegex(ValueError, "HTML"):
            build_preview(self.source, out.with_suffix(".txt"))

    def test_trailing_records_are_outside_the_selected_preview(self):
        with self.source.open("ab") as stream:
            stream.write(b"bad later row\n")
        build_preview(self.source, self.page)
        self.assertEqual(reconstruct(payload(self.page)["rows"]), "This is the previous document.")
        with self.assertRaisesRegex(ValueError, "JSONL"):
            build_preview(self.source, self.page.with_name("another.html"), record=3)

    def test_subtitle_positions_and_empty_html(self):
        sub = self.root / "demo.srt"
        sub.write_text("1\n00:00:01,000 --> 00:00:02,000\nHello there.\n", encoding="utf-8")
        build_preview(sub, self.page)
        data = payload(self.page)
        self.assertEqual(data["totals"]["format"], "srt")
        self.assertTrue(any(row.get("cues") == [1, 1] for row in data["rows"]))
        web = self.root / "blank.html"
        web.write_text("<script>invisible()</script>", encoding="utf-8")
        out = self.root / "empty.html"
        stats = build_preview(web, out)
        self.assertEqual(stats["clean_characters"], 0)
        self.assertEqual(payload(out)["rows"], [])

    def test_repeat_offsets_and_code_layout_in_the_reconstructed_output(self):
        code = "<pre>def example():\n    return 5</pre>"
        sentence = "We surveyed the shelves in the new library yesterday."
        page = self.root / "source.html"
        page.write_text(f"<p>{sentence} {sentence} We closed early.</p>{code}", encoding="utf-8")
        build_preview(page, self.page, review_repeats=True)
        data = payload(self.page)
        span, = data["rows"][0]["spans"]
        self.assertEqual(span["source_start"], 0)
        self.assertEqual(span["source_end"], len(sentence))
        self.assertEqual(reconstruct(data["rows"]),
                         sentence + "\n\nWe closed early.\n\ndef example():\n    return 5")

    def test_cli_has_document_options_and_reports_only_counts(self):
        with redirect_stdout(StringIO()) as out:
            code = main(["preview", str(self.source), "--out", str(self.page), "--record", "2",
                         "--mode", "english", "--review-noise", "--article-body", "--review-repeats"])
        self.assertEqual(code, 0)
        data = payload(self.page)
        self.assertEqual(data["totals"], json.loads(out.getvalue()))
        self.assertTrue(data["totals"]["options"]["article_body"])
        self.assertNotIn("moon", out.getvalue())
        with redirect_stderr(StringIO()) as err:
            self.assertEqual(main(["preview", str(self.source), "--out", str(self.page)]), 1)
        self.assertIn("new preview", err.getvalue())
