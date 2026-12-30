"""Repeated edge text must be source-specific, recoverable and opt-in."""

import csv
import gzip
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from klaryon.pipeline import run


FOOTER = "For more stories, subscribe to our newsletter today."
SOURCE = "private-editorial-group"


def body(i):
    return f"Researchers catalogued {i + 1} new exhibits in the regional museum."


def article(i):
    return body(i) + "\n\n" + FOOTER


class BoilerplateTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def process(self, texts, *, groups=None, enabled=True, name="run", table=False, kind="text"):
        groups = groups if groups is not None else [SOURCE] * len(texts)
        rows = []
        for i, (text, group) in enumerate(zip(texts, groups, strict=True)):
            row = {"id": str(i), kind: text}
            if group is not None:
                row["source"] = group
            rows.append(row)
        if table:
            path = self.root / (name + ".csv.gz")
            with gzip.open(path, "wt", encoding="utf-8", newline="") as stream:
                writer = csv.DictWriter(stream, fieldnames=["id", "source", kind])
                writer.writeheader()
                writer.writerows(rows)
        else:
            path = self.root / (name + ".jsonl")
            path.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
        out = self.root / name
        options = {"review_boilerplate": True} if enabled else {}
        run(path, out, dedup="none", **options)

        def records(filename):
            return [json.loads(line) for line in (out / filename).read_bytes().splitlines()]

        return records("clean.jsonl"), records("review.jsonl"), records("audit.jsonl")

    def test_default_preserves_footer_and_opt_in_reviews_all_occurrences(self):
        texts = [article(i) for i in range(3)]
        original, queue, _ = self.process(texts, enabled=False, name="control")
        self.assertEqual([r["text"] for r in original], texts)
        self.assertEqual(queue, [])
        clean, review, audit = self.process(texts)
        self.assertEqual([r["text"] for r in clean], [body(i) for i in range(3)])
        self.assertEqual([r["id"] for r in review], ["0", "1", "2"])
        for item, log in zip(review, audit, strict=True):
            self.assertEqual(item["text"], FOOTER)
            self.assertEqual(item["reason"], ["source_boilerplate"])
            block = log["blocks"][item["index"]]
            self.assertEqual(block["action"], "review")
            self.assertEqual(block["reason"], item["reason"])
        self.assertNotIn(FOOTER, json.dumps(audit))
        for path in (self.root / "run").iterdir():
            self.assertNotIn(SOURCE.encode(), path.read_bytes())

    def test_different_or_missing_sources_cannot_pool_support(self):
        texts = [article(i) for i in range(7)]
        clean, review, _ = self.process(texts, groups=["a", "a", "b", "b", None, None, None])
        self.assertEqual([r["text"] for r in clean], texts)
        self.assertEqual(review, [])

    def test_repeating_identical_content_under_new_ids_does_not_add_support(self):
        texts = [article(0)] * 4 + [article(1)]
        clean, review, _ = self.process(texts)
        self.assertEqual([r["text"] for r in clean], texts)
        self.assertEqual(review, [])

    def test_quoted_copy_cannot_hide_a_valid_vote_in_either_order(self):
        articles = [f"<p>{body(i)}</p><p>{FOOTER}</p>" for i in range(3)]
        quoted = f"<p>{body(0)}</p><p><q>{FOOTER}</q></p>"
        for position in (0, 3):
            with self.subTest(position=position):
                texts = articles.copy()
                texts.insert(position, quoted)
                name = f"quoted-{position}"
                clean, review, _ = self.process(texts, name=name, kind="html")
                expected = [body(i) for i in range(3)]
                expected.insert(position, article(0))
                self.assertEqual([r["text"] for r in clean], expected)
                self.assertEqual([r["id"] for r in review], [str(i) for i in range(4) if i != position])
                summary = json.loads((self.root / name / "summary.json").read_bytes())
                self.assertEqual(summary["boilerplate"]["distinct_prose_documents"], 3)

    def test_three_of_five_qualify_but_three_of_six_do_not(self):
        for total in (5, 6):
            texts = [article(i) if i < 3 else body(i) for i in range(total)]
            with self.subTest(total=total):
                clean, review, _ = self.process(texts, name=f"total-{total}")
                self.assertEqual(len(review), 3 if total == 5 else 0)
                self.assertEqual([r["text"] for r in clean],
                                 [body(i) for i in range(total)] if total == 5 else texts)

    def test_same_words_at_opposite_edges_cannot_pool_support(self):
        texts = [article(0), article(1), FOOTER + "\n\n" + body(2), FOOTER + "\n\n" + body(3)]
        clean, review, _ = self.process(texts)
        self.assertEqual([r["text"] for r in clean], texts)
        self.assertEqual(review, [])

    def test_recurring_factual_statement_is_preserved(self):
        fact = "The archive opens its reading room every Friday afternoon."
        texts = [body(i) + "\n\n" + fact for i in range(4)]
        clean, review, _ = self.process(texts)
        self.assertEqual([r["text"] for r in clean], texts)
        self.assertEqual(review, [])

    def test_matched_actions_and_targets_are_reviewed(self):
        for index, prompt in enumerate((
            "Please subscribe to our weekly newsletter.",
            "Please sign up for our updates.",
            "For more news, join our mailing list.",
            "Follow us on Instagram!",
            "Please share this article.",
            "Download our app today.",
        )):
            with self.subTest(prompt=prompt):
                texts = [body(i) + "\n\n" + prompt for i in range(3)]
                clean, queue, _ = self.process(texts, name=f"prompt-{index}")
                self.assertEqual([r["text"] for r in clean], [body(i) for i in range(3)])
                self.assertEqual([r["text"] for r in queue], [prompt] * 3)

    def test_extra_facts_and_unrelated_targets_are_preserved(self):
        for index, line in enumerate((
            FOOTER + " The library closes every Monday.",
            "Please join our mailing list, which closes on Tuesday.",
            "For more updates, join the children in the hall after lunch.",
            "Please join the expedition. The article details the risks.",
            "Please follow us on the route described in the newsletter.",
        )):
            with self.subTest(line=line):
                texts = [body(i) + "\n\n" + line for i in range(3)]
                clean, queue, _ = self.process(texts, name=f"fact-{index}")
                self.assertEqual([r["text"] for r in clean], texts)
                self.assertEqual(queue, [])

    def test_interior_match_and_single_paragraph_survive_a_known_footer(self):
        middle = body(3) + "\n\n" + FOOTER + "\n\n" + body(4)
        clean, review, _ = self.process([article(0), article(1), article(2), middle, FOOTER])
        self.assertEqual([r["id"] for r in review], ["0", "1", "2"])
        self.assertEqual([r["text"] for r in clean[-2:]], [middle, FOOTER])

    def test_quoted_and_fenced_examples_survive_a_known_footer(self):
        fence = chr(96) * 3
        texts = [article(0), article(1), article(2), body(3) + "\n\n> " + FOOTER,
                 body(4) + f"\n\n{fence}\n{FOOTER}\n{fence}"]
        clean, review, _ = self.process(texts)
        self.assertEqual([r["id"] for r in review], ["0", "1", "2"])
        self.assertTrue(all(FOOTER in r["text"] for r in clean[-2:]))

    def test_gzipped_csv_supports_headers_and_quoted_multiline_prose(self):
        texts = [FOOTER + "\n\n" + body(i) for i in range(3)]
        clean, review, _ = self.process(texts, table=True)
        self.assertEqual([r["text"] for r in clean], [body(i) for i in range(3)])
        self.assertEqual([r["text"] for r in review], [FOOTER] * 3)

    def test_guarded_content_is_preserved(self):
        for index, line in enumerate((
            "For more stories, subscribe to our newsletter before Friday.",
            "For more stories, subscribe to our newsletter at 12:30.",
            "For more stories, subscribe to our newsletter if you agree.",
            "For more stories, subscribe to our newsletter without payment.",
        )):
            texts = [body(i) + "\n\n" + line for i in range(3)]
            clean, queue, _ = self.process(texts, name=f"guard-{index}")
            self.assertEqual([r["text"] for r in clean], texts)
            self.assertEqual(queue, [])

    def test_input_change_between_reads_cannot_publish(self):
        source = self.root / "changing.jsonl"
        source.write_text("{}\n", encoding="utf-8")
        first = [("id", "text", article(1), SOURCE)]
        second = [("id", "text", article(2), SOURCE)]
        dest = self.root / "incomplete"
        with patch("klaryon.pipeline.sourced_records", side_effect=[first, second]):
            with self.assertRaisesRegex(ValueError, "Input changed"):
                run(source, dest, review_boilerplate=True)
        self.assertFalse(dest.exists())

    def test_only_templates_do_not_empty_a_document(self):
        other = "For more updates, join our mailing list today."
        texts = [FOOTER + "\n\n" + body(i) + "\n\n" + other for i in range(3)]
        texts.append(FOOTER + "\n\n" + other)
        clean, queue, _ = self.process(texts)
        self.assertEqual(clean[-1]["text"], texts[-1])
        self.assertEqual(len(queue), 6)
