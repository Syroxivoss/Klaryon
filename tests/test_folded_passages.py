"""Optional typography comparisons keep both input texts and their original offsets."""

from contextlib import redirect_stderr, redirect_stdout
import html
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from klaryon.cli import main
from klaryon.overlap import _passages, compare_runs
from klaryon.pipeline import run


def keys(text, mode="folded"):
    return [key for start, end, key in _passages(text, 8, mode)]


class FoldedPassageTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)

    def build(self, name, *texts):
        source = self.base / (name + ".jsonl")
        rows = [
            {"id": "private-" + str(i), "source": "publisher-" + name,
             "html": "<pre>" + html.escape(text) + "</pre>"}
            for i, text in enumerate(texts)
        ]
        source.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
        target = self.base / name
        run(source, target, dedup="none")
        return target

    def test_typography_changes_find_passages_without_changing_the_other_counts(self):
        text = "“Readers” can find the Straße map in the old café."
        variant = "READERS, can FIND THE STRASSE MAP in the OLD CAFE\u0301!"
        one = self.build("one", text, text)
        two = self.build("two", variant)
        before = {f: f.read_bytes() for f in self.base.glob("*/*")}
        strict = compare_runs(one, two, passage_words=8)
        self.assertFalse(strict["overlap"])
        self.assertNotIn("passage_mode", strict)
        self.assertEqual(strict, compare_runs(one, two, passage_words=8, passage_mode="exact"))
        options = dict(passage_words=8, passage_mode="folded", examples=5)
        result = compare_runs(one, two, **options)
        self.assertTrue(result["overlap"])
        self.assertEqual(result["passage_mode"], "folded")
        self.assertEqual(result["distinct_shared_documents"], 0)
        self.assertEqual(result["distinct_shared_sentences"], 0)
        self.assertEqual(result["distinct_shared_passages"], 3)
        self.assertEqual(result["left"]["shared_passages"], 6)
        self.assertEqual(result["left"]["covered_passage_words"], 20)
        self.assertEqual(result["right"]["shared_passage_regions"], 1)
        self.assertEqual(result["right"]["covered_passage_words"], 10)
        samples = result["examples"]
        for side, raw in (("left", text), ("right", variant)):
            passage = samples["passage_regions"][side][0]
            self.assertEqual((passage["start"], passage["end"]), (0, len(raw)))
            span = samples["passages"][0]
            self.assertEqual(raw[span[side + "_start"]:span[side + "_end"]], " ".join(raw.split()[:8]))
        reverse = compare_runs(two, one, **options)
        self.assertEqual(reverse["left"], result["right"])
        self.assertEqual(reverse["right"], result["left"])
        with patch("klaryon.overlap._MEMORY_KEYS", 0):
            self.assertEqual(compare_runs(one, two, **options), result)
        self.assertEqual(before, {f: f.read_bytes() for f in self.base.glob("*/*")})

    def test_turkish_distinguishes_dotted_and_dotless_i(self):
        one = "İzmir kıyısında iki küçük tekne sabah limana döndü."
        two = "İZMİR KIYISINDA İKİ KÜÇÜK TEKNE SABAH LİMANA DÖNDÜ!"
        self.assertEqual(len(keys(one)), 1)
        self.assertNotEqual(keys(one), keys(two))
        self.assertEqual(keys(one, "turkish"), keys(two, "turkish"))
        self.assertEqual(keys(one, "turkish"), keys(two.replace("İ", "I\u0307"), "turkish"))
        self.assertNotEqual(keys(one, "turkish"), keys(two.replace("İ", "I"), "turkish"))

    def test_numbers_symbols_apostrophes_and_order_remain_significant(self):
        for left, right in (
            ("12 mA", "12 MA"), ("- 12 mW", "+ 12 mW"), ("− 7.5 mW", "− 7.5 MW"),
            ("7.1e-5 ng", "7.1e-5 NG"), ("12mA today", "12MA today"),
            ("1.01 meters", "101 meters"), ("-4 meters", "+4 meters"),
            ("40% humidity", "40 humidity"), ("x+y changes", "X+Y changes"),
            ("abc.def changes", "ABC.DEF changes"), ("isn't changing", "is changing"),
            ("not moving", "now moving"), ("one two", "two one"),
        ):
            with self.subTest(left=left, right=right):
                first = keys(f"The board recorded {left} before the storm.")
                self.assertEqual(len(first), 1)
                self.assertNotEqual(first, keys(f"The board recorded {right} before the storm."))
        self.assertEqual(keys("A sailor's journal stayed dry throughout the storm."),
                         keys("A SAILOR'S journal stayed dry throughout the storm!"))

    def test_skipped_content_and_masks_still_break_windows(self):
        for boundary in ("[IP]", "[Email]", "a[email]b", "→", "!", "X" * 257, "\n", "\r", "\u2028"):
            text = f"A nearby mountain road {boundary} became impassable before dark"
            self.assertEqual(keys(text), [])
            self.assertEqual(keys(text, "turkish"), [])
        first = keys("12 [IP] Readers walked back from the village after dark.")
        self.assertEqual(first, keys("readers walked back from the village after dark."))

    def test_optional_cli_mode_source_keys_and_privacy(self):
        a = self.build("a", "The private journal describes a long trip inland.")
        b = self.build("b", "The PRIVATE JOURNAL describes a long trip INLAND!")
        for mode in (None, True, [], "unknown"):
            with self.assertRaisesRegex(ValueError, "passage mode"):
                compare_runs(a, b, passage_words=8, passage_mode=mode)
        args = ["overlap", str(a), str(b), "--passage-mode", "folded"]
        with redirect_stderr(StringIO()) as err:
            self.assertEqual(main(args), 1)
        self.assertIn("--passage-words", err.getvalue())
        with redirect_stdout(StringIO()) as out:
            self.assertEqual(main(args + ["--passage-words", "8", "--examples", "1", "--fail-on-match",
                                         "--source-groups", str(a) + ".jsonl", str(b) + ".jsonl"]), 3)
        data = json.loads(out.getvalue())
        self.assertEqual(data["passage_mode"], "folded")
        self.assertEqual(data["source_groups"]["distinct_shared"], 0)
        self.assertEqual(data["distinct_shared_passages"], 1)
        self.assertTrue(data["text_overlap"])
        for hidden in ("private", "journal", "publisher-", "inland", "sha256", str(a), str(b)):
            self.assertNotIn(hidden, out.getvalue().lower())
