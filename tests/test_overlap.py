"""Independent-run overlap counts, privacy and examples on synthetic texts."""

from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from klaryon.cli import main
from klaryon.integrity import file_info
from klaryon.overlap import compare_runs
from klaryon.pipeline import run
from klaryon.verify import checked_rows


_FIRST = "The library opens its reading room on Fridays."
_SECOND = "Students can reserve a place in the reading room by telephone."
_THIRD = "Students can reserve a place in the reading room by email."


class OverlapTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def build(self, name, texts, *, kind="text", **options):
        source = self.root / (name + ".jsonl")
        source.write_text("".join(
            json.dumps({"id": f"opaque-id-{i}", kind: text}) + "\n"
            for i, text in enumerate(texts)
        ), encoding="utf-8")
        out = self.root / name
        run(source, out, dedup="none", **options)
        return out

    def test_counts_per_side_distinguish_documents_occurrences_and_types(self):
        left = self.build("l", [_FIRST, _FIRST, f"{_SECOND} {_FIRST}", _THIRD])
        right = self.build("r", [_FIRST, f"{_SECOND} {_SECOND}"])
        before = {path: path.read_bytes() for path in self.root.glob("*/*")}
        report = compare_runs(left, right)
        self.assertTrue(report["overlap"])
        self.assertNotIn("examples", report)
        self.assertEqual(report["distinct_shared_documents"], 1)
        self.assertEqual(report["distinct_shared_sentences"], 2)
        self.assertEqual(report["left"], {
            "documents": 4, "eligible_documents": 4, "excluded_masked_documents": 0,
            "eligible_sentences": 5, "eligible_words": 46, "exact_documents": 2,
            "documents_with_shared_sentences": 3, "documents_with_overlap": 3,
            "shared_sentences": 4, "shared_words": 35, "shared_word_fraction": 35/46,
        })
        self.assertEqual(report["right"], {
            "documents": 2, "eligible_documents": 2, "excluded_masked_documents": 0,
            "eligible_sentences": 3, "eligible_words": 30, "exact_documents": 1,
            "documents_with_shared_sentences": 2, "documents_with_overlap": 2,
            "shared_sentences": 3, "shared_words": 30, "shared_word_fraction": 1.0,
        })
        reverse = compare_runs(right, left)
        self.assertEqual(reverse["left"], report["right"])
        self.assertEqual(reverse["right"], report["left"])
        self.assertEqual(before, {path: path.read_bytes() for path in self.root.glob("*/*")})

    def test_examples_pick_first_rows_and_longest_sentences_then_earliest(self):
        left = self.build("l", [_FIRST, _FIRST, f"{_FIRST} {_SECOND}"])
        right = self.build("r", [_SECOND, _FIRST, _FIRST])
        info = compare_runs(left, right, examples=1)["examples"]
        self.assertEqual(info["documents"], [{"left_row": 1, "right_row": 2}])
        self.assertEqual(info["sentences"], [{
            "left_row": 3, "right_row": 1, "left_start": len(_FIRST) + 1,
            "left_end": len(_FIRST) + 1 + len(_SECOND), "right_start": 0,
            "right_end": len(_SECOND), "words": 11,
        }])
        with patch("klaryon.overlap._BATCH", 1):
            self.assertEqual(compare_runs(left, right, examples=1)["examples"], info)

    def test_clean_offsets_respect_hidden_blocks_unicode_and_review_gaps(self):
        prefix = "Évora 🌍. "
        left = self.build("l", ["<nav>Menu</nav>", "<p>" + prefix + "She go home. " +
                                 _FIRST + "</p>"], kind="html", mode="english")
        right = self.build("r", [_FIRST])
        text = json.loads((left / "clean.jsonl").read_bytes())["text"]
        self.assertNotIn("She go", text)
        match = compare_runs(left, right, examples=100)["examples"]["sentences"][0]
        self.assertEqual(match["left_row"], 1)
        self.assertGreater(match["left_start"], 0)
        self.assertEqual(text[match["left_start"]:match["left_end"]], _FIRST)
        self.assertEqual(_FIRST[match["right_start"]:match["right_end"]], _FIRST)

    def test_short_sentences_count_only_for_full_documents(self):
        left = self.build("l", ["The doors close early.", "Everyone leaves by noon."])
        right = self.build("r", ["The doors close early.", "Everyone leaves by noon. It is late."])
        report = compare_runs(left, right)
        self.assertEqual(report["left"]["exact_documents"], 1)
        self.assertEqual(report["left"]["documents_with_overlap"], 1)
        self.assertIsNone(report["left"]["shared_word_fraction"])
        self.assertEqual(report["distinct_shared_sentences"], 0)

    def test_repeats_confined_to_one_side_do_not_count(self):
        left = self.build("l", [_FIRST, _FIRST, f"{_SECOND} {_SECOND}"])
        right = self.build("r", [_THIRD] * 3)
        report = compare_runs(left, right, examples=2)
        self.assertFalse(report["overlap"])
        for side in ("left", "right"):
            self.assertEqual(report[side]["shared_sentences"], 0)
            self.assertEqual(report[side]["documents_with_overlap"], 0)

    def test_code_whitespace_is_significant_only_for_exact_document_matches(self):
        left = self.build("l", ["<pre>" + _FIRST + "</pre>"], kind="html")
        spaced = _FIRST.replace("reading room", "reading     room")
        right = self.build("r", ["<pre>" + spaced + "</pre>"], kind="html")
        report = compare_runs(left, right, examples=1)
        self.assertEqual(report["distinct_shared_documents"], 0)
        self.assertEqual(report["distinct_shared_sentences"], 1)
        match = report["examples"]["sentences"][0]
        self.assertEqual((match["left_end"], match["right_end"]), (len(_FIRST), len(spaced)))

    def test_no_match_across_lines_or_on_changed_sign_case_or_word(self):
        line = "A sample weighs -24 grams in the laboratory today."
        other = [line.replace("-24", "+24"), line.replace("grams", "Grams"),
                 line.replace("today", "tonight"), line.replace("today.", "today!"),
                 line.replace("grams in", "grams\n\nin")]
        report = compare_runs(self.build("l", [line]), self.build("r", other))
        self.assertFalse(report["overlap"])
        self.assertEqual(report["left"]["eligible_sentences"], 1)
        self.assertEqual(report["left"]["shared_word_fraction"], 0.0)
        self.assertEqual(report["right"]["eligible_sentences"], 4)

    def test_masked_sentences_and_documents_abstain_but_surrounding_prose_counts(self):
        def sample(address):
            return f"Please send the parcel list to {address} before next Thursday. {_FIRST}"
        left = self.build("l", [sample("one@example.org")])
        right = self.build("r", [sample("two@example.org")])
        self.assertEqual((left / "clean.jsonl").read_bytes(), (right / "clean.jsonl").read_bytes())
        info = compare_runs(left, right)
        self.assertEqual(info["distinct_shared_documents"], 0)
        self.assertEqual(info["left"]["excluded_masked_documents"], 1)
        self.assertEqual(info["left"]["eligible_sentences"], 1)
        self.assertEqual(info["left"]["shared_words"], 8)

    def test_code_uses_the_written_layout_even_without_a_prose_audit(self):
        code = "<pre>if active:\n    report()</pre>"
        left = self.build("l", [code], kind="html")
        same = self.build("same", [code], kind="html", audit_corpus=True)
        other = self.build("other", [code.replace("    ", " ")], kind="html")
        self.assertTrue(compare_runs(left, same)["overlap"])
        self.assertFalse(compare_runs(left, other)["overlap"])

    def test_empty_clean_files_are_not_shared_documents(self):
        a = self.build("a", ["<nav>Home</nav>"], kind="html")
        b = self.build("b", ["<footer>Contact</footer>"], kind="html")
        report = compare_runs(a, b, examples=5)
        self.assertFalse(report["overlap"])
        self.assertEqual(report["examples"], {"documents": [], "sentences": []})
        for side in ("left", "right"):
            self.assertIsNone(report[side]["shared_word_fraction"])
            self.assertEqual(report[side]["documents"], 0)

    def test_rejects_same_directory_missing_metadata_and_edits(self):
        a = self.build("a", [_FIRST])
        b = self.build("b", [_SECOND])
        with self.assertRaisesRegex(ValueError, "different run"):
            compare_runs(a, a / ".." / a.name)
        for count in (101, -1, 2.5, True):
            with self.assertRaisesRegex(ValueError, "examples"):
                compare_runs(a, b, examples=count)
        summary = a / "summary.json"
        saved = json.loads(summary.read_bytes())
        summary.write_text(json.dumps({k: v for k, v in saved.items() if k != "integrity"}),
                           encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "No stored checksums"):
            compare_runs(a, b)
        summary.write_text(json.dumps(saved), encoding="utf-8")
        (b / "review.jsonl").write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "review.jsonl"):
            compare_runs(a, b)

    def test_checked_row_stream_rejects_changed_invalid_or_oversized_data(self):
        path = self.root / "x.jsonl"
        path.write_bytes(b'{"a":1}\n')
        expected = file_info(path)
        self.assertEqual(list(checked_rows(path, expected)), [(1, {"a": 1})])
        path.write_bytes(b'{"a":2}\n')
        with self.assertRaisesRegex(ValueError, "changed during analysis"):
            list(checked_rows(path, expected))
        with patch("klaryon.verify._ROW_LIMIT", 4), self.assertRaisesRegex(ValueError, "Oversized"):
            list(checked_rows(path, expected))
        for value in (b'[]', b'{"same":2,"same":3}', b'{"a":NaN}', b'\xff'):
            path.write_bytes(value)
            with self.assertRaisesRegex(ValueError, "Invalid record"):
                list(checked_rows(path, file_info(path)))

    def test_interrupted_sentence_can_share_a_passage_without_sentence_overlap(self):
        phrase = "the original survey team crossed the flooded valley"
        one = f"🌿 On Monday {phrase} at dawn."
        two = f"Yesterday {phrase} in the afternoon."
        a = self.build("a", [one, one])
        b = self.build("b", [two])
        original = {path: path.read_bytes() for path in self.root.glob("*/*")}
        self.assertFalse(compare_runs(a, b)["overlap"])
        report = compare_runs(a, b, passage_words=8, examples=5)
        self.assertTrue(report["overlap"])
        self.assertEqual(report["distinct_shared_passages"], 1)
        self.assertEqual(report["distinct_shared_documents"], 0)
        self.assertEqual(report["distinct_shared_sentences"], 0)
        self.assertEqual(report["left"]["documents_with_shared_passages"], 2)
        self.assertEqual(report["left"]["documents_with_overlap"], 2)
        self.assertEqual(report["left"]["shared_passages"], 2)
        self.assertEqual(report["right"]["shared_passages"], 1)
        self.assertEqual(report["left"]["shared_words"], 0)
        self.assertEqual(report["left"]["shared_word_fraction"], 0)
        self.assertEqual(report["left"]["eligible_passages"], 10)
        self.assertEqual(report["left"]["shared_passage_fraction"], 0.2)
        item, = report["examples"]["passages"]
        self.assertEqual(item, {"left_row": 1, "right_row": 1, "words": 8,
                                "left_start": one.index(phrase), "left_end": one.index(phrase) + len(phrase),
                                "right_start": two.index(phrase), "right_end": two.index(phrase) + len(phrase)})
        self.assertEqual(original, {path: path.read_bytes() for path in self.root.glob("*/*")})

    def test_passage_occurrences_repeat_without_multiplying_across_documents(self):
        text = f"{_FIRST} {_FIRST}"
        a = self.build("a", [text, text])
        b = self.build("b", [_FIRST, _FIRST, _FIRST])
        report = compare_runs(a, b, passage_words=8, examples=2)
        self.assertEqual(report["distinct_shared_passages"], 1)
        self.assertEqual(report["left"]["eligible_passages"], 18)
        self.assertEqual(report["left"]["shared_passages"], 4)
        self.assertEqual(report["left"]["shared_passage_regions"], 4)
        self.assertEqual(report["left"]["covered_passage_words"], 32)
        self.assertEqual(report["left"]["shared_words"], 32)
        self.assertEqual(report["left"]["documents_with_overlap"], 2)
        self.assertEqual(report["right"]["shared_passages"], 3)
        self.assertEqual(report["right"]["shared_passage_fraction"], 1.0)
        self.assertEqual(report["examples"]["passages"][0]["left_start"], 0)
        with patch("klaryon.overlap._BATCH", 1):
            self.assertEqual(compare_runs(a, b, passage_words=8, examples=2), report)
        reverse = compare_runs(b, a, passage_words=8)
        self.assertEqual(reverse["left"], report["right"])
        self.assertEqual(reverse["right"], report["left"])

    def test_overlapping_windows_count_each_position_once_across_different_sources(self):
        phrase = "the original survey team crossed the flooded valley before sunrise"
        a = self.build("a", ["They observed " + phrase + " yesterday.", "Some other document."])
        first, last = " ".join(phrase.split()[:8]), " ".join(phrase.split()[2:])
        b = self.build("b", [f"First {first} very early.", f"Later we {last} again."])
        result = compare_runs(a, b, passage_words=8, examples=1)
        self.assertEqual(result["distinct_shared_passages"], 2)
        self.assertEqual(result["left"]["shared_passage_regions"], 1)
        self.assertEqual(result["left"]["covered_passage_words"], 10)
        self.assertEqual(result["right"]["shared_passage_regions"], 2)
        self.assertEqual(result["right"]["covered_passage_words"], 16)
        regions = result["examples"]["passage_regions"]
        start = len("They observed ")
        self.assertEqual(regions["left"], [{"row": 1, "start": start, "end": start + len(phrase),
                                            "words": 10, "windows": 2}])
        self.assertEqual(len(regions["right"]), 1)
        self.assertEqual(regions["right"][0]["row"], 1)
        with patch("klaryon.overlap._MEMORY_KEYS", 0):
            self.assertEqual(compare_runs(a, b, passage_words=8, examples=1), result)

    def test_longest_region_examples_first_and_no_bridge_at_line_break(self):
        a = self.build("a", [f"<pre>{_FIRST}\n{_SECOND}</pre>"], kind="html")
        b = self.build("b", [_SECOND, _FIRST])
        result = compare_runs(a, b, passage_words=8, examples=1)
        info = result["left"]
        self.assertEqual(info["shared_passages"], 5)
        self.assertEqual(info["shared_passage_regions"], 2)
        self.assertEqual(info["covered_passage_words"], 19)
        self.assertEqual(info["shared_words"], 19)
        longest, = result["examples"]["passage_regions"]["left"]
        self.assertEqual((longest["row"], longest["start"], longest["words"], longest["windows"]),
                         (1, len(_FIRST) + 1, 11, 4))

    def test_coverage_rechecks_clean_bytes_including_unmatched_rows(self):
        a = self.build("a", [_FIRST, _SECOND])
        b = self.build("b", [_FIRST])
        reads = 0

        def change_during_replay(path, expected):
            nonlocal reads
            if path == a / "clean.jsonl":
                reads += 1
                if reads == 2:
                    path.write_bytes(path.read_bytes().replace(b"telephone", b"cellphone"))
            yield from checked_rows(path, expected)

        with patch("klaryon.overlap.checked_rows", side_effect=change_during_replay):
            with self.assertRaisesRegex(ValueError, "changed during analysis"):
                compare_runs(a, b, passage_words=8)
        self.assertEqual(reads, 2)

    def test_passage_conserves_numbers_case_punctuation_and_line_boundaries(self):
        phrase = "the meter registered -24 grams before each test"
        other = [phrase.replace("-24", "+24"), phrase.replace("grams", "Grams"),
                 phrase.replace("meter", "meter,"), phrase.replace("grams", "grams\n\n"),
                 phrase.replace("grams", "grams [IP]"), phrase.replace("meter", "meter —"),
                 phrase.replace("grams", "grams " + "x" * 257)]
        a = self.build("a", ["First " + phrase + " at dawn."])
        b = self.build("b", [f"<pre>{sample}</pre>" for sample in other], kind="html")
        info = compare_runs(a, b, passage_words=8)
        self.assertFalse(info["overlap"])
        self.assertEqual(info["right"]["eligible_passages"], 3)

    def test_separated_sign_and_unicode_spelling_keep_original_offsets(self):
        end = "grammes au café après le dernier contrôle"
        short = "-\u00a024 " + end
        long = "− 24 " + end
        decomposed = "-    24 " + end.replace("é", "e\u0301")
        a = self.build("a", [f"<pre>{short}</pre>"], kind="html")
        b = self.build("b", [f"<pre>+ 24 {end}</pre>", f"<pre>{long}</pre>"], kind="html")
        self.assertFalse(compare_runs(a, b, passage_words=8)["overlap"])
        c = self.build("c", [f"<pre>{decomposed}</pre>"], kind="html")
        item, = compare_runs(a, c, passage_words=8, examples=1)["examples"]["passages"]
        self.assertEqual((item["left_start"], item["left_end"]), (0, len(short)))
        self.assertEqual((item["right_start"], item["right_end"]), (0, len(decomposed)))

    def test_passages_abstain_at_masks_and_sentence_review_gaps(self):
        opening, closing = "The library opens on", "Fridays after the inspection."
        a = self.build("a", [f"{opening} owner@example.org {closing}",
                             f"{opening} [ip] {closing}", f"{opening}. She go home. {closing}"],
                       mode="english")
        b = self.build("b", [f"{opening} {closing}", f"{opening}. {closing}"])
        info = compare_runs(a, b, passage_words=8, examples=1)
        self.assertFalse(info["overlap"])
        self.assertEqual(info["left"]["eligible_passages"], 0)
        self.assertIsNone(info["left"]["shared_passage_fraction"])
        self.assertEqual(info["examples"]["passages"], [])
        self.assertEqual(info["right"]["eligible_passages"], 2)

    def test_passage_cli_privacy_length_checks_and_optional_gate(self):
        a = self.build("a", ["First we saw the local team arrive on the ferry this afternoon."])
        b = self.build("b", ["Yesterday we saw the local team arrive on the ferry before noon."])
        for length in (7, 0, -1, 65, 12.5, True):
            with self.assertRaisesRegex(ValueError, "passage length"):
                compare_runs(a, b, passage_words=length)
        args = ["overlap", str(a), str(b), "--fail-on-match"]
        for options, status in (([], 0), (["--passage-words", "64"], 0),
                                (["--passage-words", "8", "--examples", "1"], 3)):
            with redirect_stdout(StringIO()) as output:
                self.assertEqual(main(args + options), status)
            report = json.loads(output.getvalue())
            self.assertEqual(bool(options), "passage_words" in report)
            if status:
                self.assertEqual(len(report["examples"]["passages"]), 1)
            for value in ("opaque-id", "team", "ferry", "sha256", str(a), str(b)):
                self.assertNotIn(value, output.getvalue())

    def test_cli_explicit_gate_and_no_text_ids_or_digests(self):
        left = self.build("a", [_FIRST])
        right = self.build("b", [_FIRST])
        control = self.build("c", [_SECOND])
        for other, flags, expected in ((right, [], 0), (right, ["--fail-on-match"], 3),
                                       (control, ["--fail-on-match"], 0)):
            args = ["overlap", str(left), str(other), "--examples", "2", *flags]
            with redirect_stdout(StringIO()) as output:
                self.assertEqual(main(args), expected)
            report = json.loads(output.getvalue())
            self.assertEqual(report["overlap"], other == right)
            for value in ("opaque-id", "library", "sha256", str(left), "reserve"):
                self.assertNotIn(value, output.getvalue())
        with redirect_stderr(StringIO()) as error:
            self.assertEqual(main(["overlap", str(left), str(right), "--examples", "-3"]), 1)
        self.assertIn("examples", error.getvalue())
