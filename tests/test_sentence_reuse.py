"""Sentence coverage is diagnostic and every reference points into clean text."""

from collections import Counter
import json
from pathlib import Path
import random
from tempfile import TemporaryDirectory
import unittest

from klaryon.pipeline import run


COMMON = "The library stores all of its original records upstairs."
LONG = "Volunteers catalogued the entire collection of regional maps before moving the heavy tables."


class ReuseTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def process(self, records, name="run", **options):
        source = self.root / (name + ".jsonl")
        source.write_text("".join(json.dumps({"id": str(i), **row}) + "\n"
                                  for i, row in enumerate(records)), encoding="utf-8")
        out = self.root / name
        summary = run(source, out, audit_corpus=True, **options)

        def read(filename):
            return [json.loads(s) for s in (out / filename).read_bytes().splitlines()]

        clean, audit = read("clean.jsonl"), read("audit.jsonl")
        self.assertNotIn("library", json.dumps(audit))
        self.assertNotIn("catalogued", json.dumps(summary))
        for row in audit:
            if row["written"]:
                continue
            self.assertNotIn("corpus", row)
        stats = [r["corpus"]["sentence_reuse"] for r in audit if r["written"]]
        for i, row in enumerate(stats):
            longest = row["longest"]
            if longest is None:
                continue
            other = longest["other_row"] - 1
            self.assertNotEqual(i, other)
            self.assertTrue(0 <= other < len(clean))
            first = clean[i]["text"][longest["start"]:longest["end"]]
            second = clean[other]["text"][longest["other_start"]:longest["other_end"]]
            self.assertTrue(first)
            self.assertEqual(first.split(), second.split())
        return [r["text"] for r in clean], stats, summary["corpus"]["sentence_reuse"]

    def test_own_repeats_do_not_create_a_peer_and_distinct_sources_do(self):
        records = [{"text": f"{COMMON} {COMMON}"},
                   {"text": LONG}, {"text": f"{COMMON} {LONG}"}]
        _, singleton, _ = self.process(records[:1], "alone")
        self.assertEqual(singleton[0]["shared_sentences"], 0)
        self.assertEqual(singleton[0]["shared_fraction"], 0)
        self.assertIsNone(singleton[0]["longest"])
        _, stats, summary = self.process(records)
        self.assertEqual([s["shared_sentences"] for s in stats], [2, 1, 2])
        self.assertEqual([s["shared_words"] for s in stats], [18, 13, 22])
        self.assertEqual(stats[2]["longest"]["words"], 13)
        self.assertEqual(stats[2]["longest"]["other_row"], 2)
        self.assertEqual(summary["distinct_shared_sentences"], 2)
        self.assertEqual(summary["documents_with_shared_sentences"], 3)
        self.assertEqual(summary["shared_words"], 53)
        self.assertEqual(summary["eligible_words"], 53)
        self.assertEqual(summary["shared_fraction"], 1)

    def test_longest_match_uses_clean_offsets_after_masking_structure_and_review(self):
        records = [
            {"html": "<nav>Hidden</nav>"},
            {"text": "# Title\n\nA note from reader@example.org. She go home. " + COMMON},
            {"html": f"<h2>Café</h2><pre>  code()</pre><p>{COMMON}</p>"},
            {"text": "# Title\n\nA note from reader@example.org. She go home. " + COMMON},
        ]
        clean, stats, _ = self.process(records, mode="english")
        self.assertEqual(len(clean), 2)
        self.assertIn("[EMAIL]", clean[0])
        self.assertNotIn("She go", clean[0])
        for i, s in enumerate(stats):
            self.assertEqual(s["longest"]["start"], clean[i].index(COMMON))
            self.assertEqual(s["longest"]["other_row"], 2 - i)
            self.assertEqual(s["eligible_sentences"], 1)

    def test_whitespace_is_folded_but_changes_to_numbers_case_and_signs_survive(self):
        source = "The next measurement changed by +12 mW during this experiment."
        texts = [source, source.replace("by", "  by  "), source.replace("+", "-"),
                 source.replace("12", "10"), source.replace("mW", "MW"),
                 source.replace("changed", "did not change"), source.replace(".", "?")]
        clean, stats, _ = self.process([{"text": text} for text in texts], dedup="none")
        self.assertEqual(clean, texts)
        self.assertEqual([s["shared_sentences"] for s in stats], [1, 1, 0, 0, 0, 0, 0])

    def test_excludes_short_incomplete_masked_code_and_removed_sentences(self):
        masked = "The curator will send the latest report to private@example.org on Friday."
        records = [{"text": "One two three four five six seven. " + masked + " " + LONG[:-1]},
                   {"html": f"<p>{masked} {LONG[:-1]}</p><pre>{LONG}</pre>"},
                   {"text": "She go to the library every day before lunch. Books."},
                   {"text": "# Only a title"}]
        _, stats, summary = self.process(records, mode="english", dedup="none")
        for row in stats:
            self.assertEqual(row["eligible_sentences"], 0)
            self.assertIsNone(row["shared_fraction"])
        self.assertIsNone(summary["shared_fraction"])

    def test_fraction_uses_eligible_words_and_counts_do_not_depend_on_order(self):
        unique = "Each editor decided which catalogue entries to publish today."
        texts = [COMMON, COMMON + " " + unique + " Brief.", "A short addition. " + COMMON]
        for i, order in enumerate((texts, texts[::-1])):
            _, stats, summary = self.process([{"text": s} for s in order], str(i))
            self.assertEqual(stats[1]["shared_fraction"], 0.5)
            self.assertEqual(summary["shared_fraction"], 0.75)
            self.assertEqual(summary["distinct_shared_sentences"], 1)

    def test_exact_copies_require_two_written_documents(self):
        documents = [{"text": COMMON}] * 2
        _, stats, _ = self.process(documents, "dedup")
        self.assertEqual(len(stats), 1)
        self.assertEqual(stats[0]["shared_words"], 0)
        _, stats, _ = self.process(documents, "all", dedup="none")
        self.assertEqual([r["shared_words"] for r in stats], [9, 9])

    def test_tied_matches_use_the_earliest_clean_offset(self):
        another = "The library stores all of its historical maps downstairs."
        _, stats, _ = self.process([{"text": COMMON + " " + another}, {"text": another}, {"text": COMMON}])
        self.assertEqual(stats[0]["longest"]["start"], 0)
        self.assertEqual(stats[0]["longest"]["other_row"], 3)

    def test_fingerprints_agree_with_direct_text_counts_across_commit_batches(self):
        rng = random.Random(4813)
        library = [
            f"The collection holds {i} books and folder{i} contains group{i} from "
            + " ".join(f"section{j}" for j in range(1 + i % 5)) + "."
            for i in range(100)
        ]
        # Do not use the production tokenizer or hashing scheme for this reference.
        groups = []
        for i in range(260):
            items = rng.sample(library, 2 + i % 5)
            if i % 3 == 0:
                items.append(items[0])
            items.append(f"The last entry in this catalogue belongs to collection {i}.")
            groups.append(items)
        counts = Counter(text for group in groups for text in set(group))
        clean, stats, summary = self.process([{"text": " ".join(g)} for g in groups], dedup="none")
        self.assertEqual(len(clean), len(groups))
        self.assertEqual(summary["distinct_shared_sentences"], sum(n > 1 for n in counts.values()))
        self.assertEqual(summary["documents_with_shared_sentences"], len(groups))
        for group, row in zip(groups, stats, strict=True):
            shared = [s for s in group if counts[s] > 1]
            expected = sum(len(s.split()) for s in shared)
            total = sum(len(s.split()) for s in group)
            self.assertEqual(row["shared_sentences"], len(shared))
            self.assertEqual(row["eligible_words"], total)
            self.assertEqual(row["shared_words"], expected)
            self.assertEqual(row["shared_fraction"], expected / total)
            self.assertEqual(row["longest"]["words"], max(len(s.split()) for s in shared))

    def test_batch_flush_does_not_reset_occurrences_or_first_location(self):
        filler = " ".join(f"item{i}" for i in range(4200)) + "."
        clean, stats, _ = self.process([{"text": f"{COMMON} {filler} {COMMON}"}, {"text": COMMON}])
        self.assertEqual(stats[0]["shared_sentences"], 2)
        self.assertEqual(stats[0]["longest"]["start"], clean[0].index(COMMON))
        self.assertEqual(stats[0]["shared_words"], 18)
        self.assertEqual(stats[1]["shared_words"], 9)
