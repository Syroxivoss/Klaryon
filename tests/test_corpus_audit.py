"""Corpus statistics must be advisory, private and scoped to written prose."""

import json
from io import StringIO
from math import log
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from klaryon.corpus import CorpusIndex
from klaryon.pipeline import run


SHORT = "Bright stars light the valley."
LONG = "Bright stars light the valley before dawn."


def _rows(path):
    return [json.loads(line) for line in path.read_bytes().splitlines()]


class CorpusAuditTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def source(self, *records):
        path = self.root / "input.jsonl"
        path.write_text("".join(json.dumps(row) + "\n" for row in records), encoding="utf-8")
        return path

    def test_streaming_and_path_audits_agree_without_closing_owned_streams(self):
        def prepare(index):
            return "".join(json.dumps({"written": True, "corpus": index.observe([text])}) + "\n"
                           for text in (SHORT, LONG, SHORT))

        pending = self.root / "pending.jsonl"
        final = self.root / "final.jsonl"
        with CorpusIndex(self.root / "first.sqlite") as first:
            pending.write_text(prepare(first), encoding="utf-8")
            summary = first.finish(pending, final)
        with CorpusIndex(self.root / "second.sqlite") as second:
            rows, output = StringIO(prepare(second)), StringIO()
            self.assertEqual(second.finish_streams(rows, output), summary)
            self.assertFalse(rows.closed)
            self.assertEqual(output.getvalue().encode(), final.read_bytes())

    def test_failed_completion_rolls_back_and_retry_counts_each_occurrence_once(self):
        class BrokenOutput(StringIO):
            def write(self, text):
                if self.tell():
                    raise OSError("Interrupted stream")
                return super().write(text)

        repeated = "The research team examined the water samples at dawn."
        with CorpusIndex(self.root / "index.sqlite") as index:
            data = "".join(json.dumps({"written": True, "corpus": index.observe([repeated])}) + "\n"
                           for _ in range(3))
            with self.assertRaisesRegex(OSError, "Interrupted stream"):
                index.finish_streams(StringIO(data), BrokenOutput())
            self.assertFalse(index.db.in_transaction)
            names = {r[0] for r in index.db.execute("SELECT name FROM sqlite_master")}
            self.assertFalse(names & {"exclusive", "frequency", "shared"})
            out = StringIO()
            result = index.finish_streams(StringIO(data), out)
            self.assertFalse(index.db.in_transaction)
            self.assertEqual(len(out.getvalue().splitlines()), 3)
            self.assertEqual(result["sentence_reuse"]["shared_words"], 27)
            self.assertEqual(result["sentence_reuse"]["documents_with_shared_sentences"], 3)

    def test_sorted_batches_bind_every_key_at_statement_size_boundaries(self):
        sizes = [0, 1, 2, 3, 7, 8, 9, 63, 64, 65, 127, 128, 129, 255, 256, 257, 4095, 4096]
        with CorpusIndex(self.root / "batches.sqlite") as index:
            index.db.setlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER, 129)
            for doc, size in enumerate(sizes, start=1):
                keys = [i.to_bytes(16, "little") for i in reversed(range(size))]
                index.documents = doc
                for _ in range(2):
                    index._store(keys, terms=True)
                    index._store(keys, terms=False)
                stored = index.db.execute("SELECT term FROM terms WHERE doc=?", (doc,))
                self.assertEqual({item[0] for item in stored}, set(keys))
                current = index.db.execute("SELECT phrase FROM current_phrases")
                self.assertEqual({item[0] for item in current}, set(keys))
                index.db.execute("DELETE FROM current_phrases")

    def test_global_frequencies_and_prefix_novelty_have_different_order_semantics(self):
        a = {"id": "a", "text": SHORT}
        b = {"id": "b", "text": LONG}
        for name, records in (("ab", (a, b)), ("ba", (b, a))):
            out = self.root / name
            run(self.source(*records), out, audit_corpus=True)
            rows = {r["id"]: r["corpus"] for r in _rows(out / "audit.jsonl")}
            self.assertEqual(rows["a"]["shared_terms"], 5)
            self.assertEqual(rows["b"]["shared_terms"], 5)
            self.assertAlmostEqual(rows["a"]["mean_idf"], 1.0)
            self.assertAlmostEqual(rows["b"]["mean_idf"], 1.0 + 2 * log(3 / 2) / 7)
            self.assertEqual(rows["a"]["unique_phrases"], 1)
            self.assertEqual(rows["b"]["unique_phrases"], 3)
            self.assertEqual(rows["a"]["new_phrases"], 1 if name == "ab" else 0)
            self.assertEqual(rows["b"]["new_phrases"], 2 if name == "ab" else 3)
            self.assertEqual(rows["a"]["novelty"], 1.0 if name == "ab" else 0.0)
            self.assertAlmostEqual(rows["b"]["novelty"], 2 / 3 if name == "ab" else 1.0)

    def test_casefolded_phrases_count_once_per_document_and_never_cross_boundaries(self):
        source = self.source(
            {"id": "a", "text": SHORT + " " + SHORT.lower()},
            {"id": "b", "text": "Clouds covered nearby hills. Rain washed empty streets."
                                "\n\nBirds flew above rooftops."},
        )
        run(source, self.root / "run", audit_corpus=True)
        repeated, separate = [r["corpus"] for r in _rows(self.root / "run" / "audit.jsonl")]
        self.assertEqual((repeated["terms"], repeated["unique_terms"]), (10, 5))
        self.assertEqual(repeated["shared_terms"], 0)
        self.assertEqual((repeated["unique_phrases"], repeated["new_phrases"]), (1, 1))
        self.assertEqual(repeated["novelty"], 1.0)
        self.assertEqual(separate["terms"], 12)
        self.assertEqual((separate["unique_phrases"], separate["new_phrases"]), (0, 0))
        self.assertIsNone(separate["novelty"])

    def test_cli_preserves_files_and_excludes_unwritten_documents_and_nonprose(self):
        source = self.source(
            {"id": "a", "text": LONG},
            {"id": "b", "text": LONG},
            {"id": "c", "html": "<nav>Bright stars</nav>"},
            {"id": "d", "html": "<pre>print('valley')</pre>"},
            {"id": "e", "text": "She go home."},
            {"id": "f", "text": "A river winds through quiet forests."},
        )
        plain, audited = self.root / "plain", self.root / "audited"
        run(source, plain)
        subprocess.run([sys.executable, "-B", "-m", "klaryon", "filter", str(source),
                        "--out", str(audited), "--audit-corpus"], capture_output=True, check=True)
        for filename in ("clean.jsonl", "review.jsonl"):
            self.assertEqual((plain / filename).read_bytes(), (audited / filename).read_bytes())
        original = _rows(plain / "audit.jsonl")
        rows = _rows(audited / "audit.jsonl")
        self.assertEqual([r["id"] for r in rows if "corpus" in r], ["a", "d", "f"])
        self.assertEqual(rows[0]["corpus"]["shared_terms"], 0)
        self.assertAlmostEqual(rows[0]["corpus"]["mean_idf"], 1 + log(3 / 2))
        self.assertEqual(rows[3]["corpus"]["terms"], 0)
        self.assertIsNone(rows[3]["corpus"]["mean_idf"])
        self.assertIsNone(rows[3]["corpus"]["novelty"])
        for term in ("bright", "valley", "forests"):
            self.assertNotIn(term, json.dumps(rows).casefold())
        for row in rows:
            row.pop("corpus", None)
        self.assertEqual(rows, original)

    def test_closing_quotes_end_runs_without_splitting_contractions(self):
        texts = ['"Red birds fly." Blue birds sing.', '“Red birds fly!” Blue birds sing.',
                 "‘Birds don’t fly?’ Blue birds sing.", "('Red birds fly.') Blue birds sing."]
        source = self.source(*({"id": str(i), "text": text} for i, text in enumerate(texts)))
        run(source, self.root / "quoted", dedup="none", audit_density=True, audit_corpus=True)
        rows = _rows(self.root / "quoted" / "audit.jsonl")
        self.assertEqual(len(rows), len(texts))
        for row in rows:
            self.assertEqual(row["density"]["trigrams"], 2)
            self.assertEqual(row["corpus"]["terms"], 6)
            self.assertEqual(row["corpus"]["unique_phrases"], 0)

    def test_review_gap_does_not_create_a_phrase(self):
        text = "Swallows returned today. She go home. Shadows grew longer."
        source = self.source({"id": "a", "text": text})
        run(source, self.root / "run", mode="english", audit_corpus=True)
        row, = _rows(self.root / "run" / "audit.jsonl")
        self.assertEqual(row["corpus"]["terms"], 6)
        self.assertEqual(row["corpus"]["unique_phrases"], 0)
        self.assertIsNone(row["corpus"]["novelty"])

    def test_exclusive_counts_match_in_either_input_order(self):
        opening = "The library opens its reading room on Fridays."
        maps = "Maps are available at the main desk."
        texts = [opening, opening + " " + maps, opening.replace("Fridays", "Saturdays"),
                 maps, "Visitors can reserve a place by telephone."]
        records = [{"id": chr(65 + i), "text": v} for i, v in enumerate(texts)]
        expected = {"A": 0, "B": 0, "C": 1, "D": 0, "E": 3}
        for name, items in (("forward", records), ("reverse", records[::-1])):
            out = self.root / name
            summary = run(self.source(*items), out, audit_corpus=True, audit_density=True)
            audit = _rows(out / "audit.jsonl")
            exclusive = {r["id"]: r["corpus"]["exclusive_phrases"] for r in audit}
            self.assertEqual(exclusive, expected)
            self.assertEqual(summary["corpus"]["unique_phrases"], 11)
            self.assertEqual(summary["corpus"]["exclusive_phrases"], 4)
            self.assertEqual(summary["corpus"]["documents_with_shared_phrases"], 4)
            reuse = summary["corpus"]["sentence_reuse"]
            self.assertEqual((reuse["shared_words"], reuse["eligible_words"]), (16, 24))
            self.assertEqual(reuse["shared_fraction"], 2 / 3)
            by_id = {r["id"]: r["corpus"]["sentence_reuse"] for r in audit}
            for current, target in (("A", "B"), ("B", "A")):
                peer = by_id[current]["longest"]["other_row"]
                self.assertEqual(audit[peer - 1]["id"], target)
            self.assertEqual(by_id["C"]["shared_fraction"], 0)
            for letter in ("D", "E"):
                self.assertIsNone(by_id[letter]["shared_fraction"])
            self.assertEqual(sum(r["corpus"]["new_phrases"] for r in audit), 11)
            self.assertTrue(all(r["density"]["words"] == r["corpus"]["terms"] for r in audit))

    def test_empty_selection_is_valid_and_does_not_publish_an_index(self):
        source = self.source({"id": "empty", "html": "<nav>Skip to content</nav>"})
        out = self.root / "empty"
        summary = run(source, out, audit_corpus=True)
        self.assertEqual(summary["corpus"]["documents"], 0)
        self.assertEqual(summary["corpus"]["unique_phrases"], 0)
        self.assertEqual({p.name for p in out.iterdir()},
                         {"audit.jsonl", "review.jsonl", "clean.jsonl", "summary.json"})

    def test_chunk_flush_is_transparent_to_term_and_phrase_counts(self):
        words = [f"word{i}" for i in range(4500)]
        text = " ".join(words) + "."
        source = self.source({"id": "one", "text": text}, {"id": "two", "text": text.upper()})
        out = self.root / "large"
        run(source, out, dedup="none", audit_corpus=True)
        first, second = [r["corpus"] for r in _rows(out / "audit.jsonl")]
        self.assertEqual((first["unique_terms"], first["shared_terms"]), (4500, 4500))
        self.assertEqual(first["new_phrases"], 4496)
        self.assertEqual(first["exclusive_phrases"], 0)
        self.assertEqual(second["new_phrases"], 0)
        self.assertEqual(second["mean_idf"], 1.0)

    def test_direct_density_normalizes_unicode_before_tokenization(self):
        from klaryon import inspect_density
        a = "The café welcomes early visitors."
        b = "The cafe\u0301 welcomes early visitors."
        self.assertEqual(inspect_density(a + " " + b).trigram_diversity, 0.5)

    def test_frequency_and_ownership_span_multiple_commit_batches(self):
        records = [{"id": str(i), "text": SHORT} for i in range(257)]
        out = self.root / "many"
        summary = run(self.source(*records), out, dedup="none", audit_corpus=True)
        self.assertEqual(summary["corpus"]["prose_documents"], 257)
        self.assertEqual(summary["corpus"]["unique_phrases"], 1)
        self.assertEqual(summary["corpus"]["exclusive_phrases"], 0)
        rows = _rows(out / "audit.jsonl")
        self.assertEqual(rows[0]["corpus"]["new_phrases"], 1)
        self.assertEqual(rows[-1]["corpus"]["new_phrases"], 0)
        self.assertTrue(all(row["corpus"]["mean_idf"] == 1.0 for row in rows))

    def test_failed_input_discards_the_partial_corpus_index(self):
        record = {"id": "duplicate", "text": LONG}
        source = self.source(record, record)
        out = self.root / "invalid"
        with self.assertRaisesRegex(ValueError, "Duplicate id"):
            run(source, out, audit_corpus=True)
        self.assertEqual(list(self.root.iterdir()), [source])
