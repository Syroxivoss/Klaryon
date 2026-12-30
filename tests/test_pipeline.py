"""End-to-end tests of the offline file pipeline, isolated from real datasets."""

import json
import tempfile
import unittest
from pathlib import Path

from klaryon.pipeline import run


ARTICLE = "Volunteers repaired the reading desks and reopened the café on Friday morning."
SECOND = "A distant clock struck twelve as the children finally returned from school."


class PipelineTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.destination = self.root / "results"

    def write(self, name, content):
        source = self.root / name
        source.write_text(content, encoding="utf-8")
        return source

    def documents(self, *records):
        data = "".join(json.dumps(doc, ensure_ascii=False) + "\n" for doc in records)
        return self.write("input.jsonl", data)

    def rows(self, name):
        data = (self.destination / name).read_text(encoding="utf-8")
        return [json.loads(line) for line in data.splitlines()]

    def test_single_text_file_and_summary(self):
        source = self.write("story.txt", ARTICLE)
        original = source.read_bytes()
        summary = run(source, self.destination)
        self.assertEqual(source.read_bytes(), original)
        self.assertIsInstance(summary, dict)
        self.assertEqual(
            summary, json.loads((self.destination / "summary.json").read_text("utf-8"))
        )
        self.assertEqual([r["text"] for r in self.rows("clean.jsonl")], [ARTICLE])
        self.assertEqual(self.rows("review.jsonl"), [])
        self.assertEqual(len(self.rows("audit.jsonl")), 1)

    def test_html_keeps_body_and_excludes_hidden_and_navigation(self):
        html = f"<nav>Menu</nav><article><p>{ARTICLE}</p></article><script>secret()</script>"
        source = self.write("page.html", html)
        run(source, self.destination)
        self.assertEqual(self.rows("clean.jsonl")[0]["text"], ARTICLE)
        self.assertEqual(source.read_text(encoding="utf-8"), html)

    def test_mixed_documents_preserve_ids_and_exclude_cleaned_copies(self):
        source = self.documents(
            {"id": "01-ç", "text": ARTICLE},
            {"id": "02", "html": f"<nav>Links</nav><article><p>{ARTICLE}</p></article>"},
            {"id": "03", "html": f"<main>{SECOND}</main>"},
        )
        run(source, self.destination, mode="baseline", dedup="exact")
        clean = [(r["id"], r["text"]) for r in self.rows("clean.jsonl")]
        self.assertEqual(clean, [("01-ç", ARTICLE), ("03", SECOND)])
        audit = self.rows("audit.jsonl")
        self.assertEqual([r["id"] for r in audit], ["01-ç", "02", "03"])
        self.assertNotIn("Volunteers repaired", json.dumps(audit))
        self.assertNotIn("A distant clock", json.dumps(audit))

    def test_review_is_per_block_and_does_not_leak_to_training_or_audit(self):
        source = self.documents(
            {"id": "m", "html": f"<article><p>{ARTICLE}</p>"
             "<p>She go to the park with friends.</p>"
             "<p>They is sending mail to reader@example.org today.</p></article>"},
            {"id": "n", "html": "<nav>Private menu</nav>"},
        )
        run(source, self.destination)
        self.assertEqual([r["text"] for r in self.rows("clean.jsonl")], [ARTICLE])
        review = self.rows("review.jsonl")
        self.assertEqual([r["id"] for r in review], ["m", "m"])
        self.assertIn("She go", review[0]["text"])
        self.assertIn("[EMAIL]", review[1]["text"])
        self.assertNotIn("reader@example.org", json.dumps(review))
        audit = self.rows("audit.jsonl")
        self.assertEqual([r["id"] for r in audit], ["m", "n"])
        for fragment in ("She go", "Volunteers repaired", "Private menu", "reader@example.org"):
            self.assertNotIn(fragment, json.dumps(audit))

    def test_invalid_records_fail_without_committing_partial_output(self):
        first = {"id": "sample", "text": ARTICLE}
        for bad in (
            {"id": "sample", "text": SECOND},
            {"text": ARTICLE},
            {"id": "bad"},
            {"id": 12, "text": ARTICLE},
            {"id": "bad", "text": 12},
            {"id": "bad", "html": None},
            {"id": "bad", "html": ARTICLE, "text": SECOND},
            [1, 2],
        ):
            with self.subTest(record=bad):
                source = self.documents(first, bad)
                original = source.read_bytes()
                with self.assertRaises(ValueError):
                    run(source, self.destination)
                self.assertFalse(self.destination.exists())
                self.assertEqual(source.read_bytes(), original)

    def test_malformed_jsonl_leaves_source_untouched_and_can_be_retried(self):
        doc = {"id": "first", "text": ARTICLE}
        source = self.write("input.jsonl", json.dumps(doc) + "\n" + '{"id":\n')
        original = source.read_bytes()
        with self.assertRaises(ValueError):
            run(source, self.destination)
        self.assertFalse(self.destination.exists())
        self.assertEqual(source.read_bytes(), original)
        self.documents(doc)
        run(source, self.destination)
        self.assertEqual(self.rows("clean.jsonl")[0]["id"], "first")

    def test_reject_unsupported_input_format(self):
        source = self.write("data.xml", "<document>Example.</document>")
        with self.assertRaises(ValueError):
            run(source, self.destination)
        self.assertFalse(self.destination.exists())

    def test_existing_output_is_preserved_even_if_empty(self):
        source = self.write("story.txt", ARTICLE)
        self.destination.mkdir()
        with self.assertRaises(FileExistsError):
            run(source, self.destination)
        self.assertEqual(list(self.destination.iterdir()), [])
        existing = self.destination / "clean.jsonl"
        existing.write_bytes(b"do not overwrite")
        with self.assertRaises(FileExistsError):
            run(source, self.destination)
        self.assertEqual(existing.read_bytes(), b"do not overwrite")

    def test_modes_and_decision_counts_match_written_files(self):
        source = self.documents(
            {"id": "1", "text": ARTICLE}, {"id": "2", "text": ARTICLE},
            {"id": "3", "html": "<nav>Discard</nav>"},
        )
        for strategy in ("none", "exact", "near"):
            with self.subTest(strategy=strategy):
                self.destination = self.root / strategy
                summary = run(source, self.destination, dedup=strategy)
                self.assertEqual(summary["documents"], 3)
                self.assertEqual(summary["written"], len(self.rows("clean.jsonl")))
                self.assertEqual(summary["empty_after_filter"], 1)
                self.assertEqual(summary["duplicates"], {} if strategy == "none" else {"exact": 1})
                audit = self.rows("audit.jsonl")
                self.assertEqual([r["written"] for r in audit], [True, strategy == "none", False])
                if strategy != "none":
                    self.assertEqual(audit[1]["duplicate"]["of"], "1")

    def test_bad_utf8_repeated_keys_and_empty_stream_are_rejected(self):
        source = self.root / "data.jsonl"
        for raw in (b'{"id":"a","id":"b","text":"sample"}', b'{"id":"c","text":"\xff"}', b" \n"):
            with self.subTest(raw=raw):
                source.write_bytes(raw)
                with self.assertRaises(ValueError):
                    run(source, self.destination)
                self.assertFalse(self.destination.exists())
                self.assertEqual(list(self.root.iterdir()), [source])
