"""Independent checks for equal-size reference comparisons."""
from contextlib import redirect_stderr, redirect_stdout
import gzip
from io import StringIO
import json
from pathlib import Path
from random import Random
from statistics import fmean
import tempfile
import unittest

from klaryon.budget import compare_budget
from klaryon.cli import main


def record(name, reference, *outputs):
    return {"id": name, "reference": reference, "outputs": list(outputs)}


def longest(left, right):
    """Ordinary dynamic programming, without bit vectors."""
    last = [0] * (len(right) + 1)
    for a in left:
        row = [0]
        for j, b in enumerate(right):
            row.append(max(row[-1], last[j + 1], last[j] + (a == b)))
        last = row
    return last[-1]


def consecutive(reference, blocks):
    remaining = [reference[i:i + 4] for i in range(len(reference) - 3)]
    hits = 0
    for block in blocks:
        for i in range(len(block) - 3):
            group = block[i:i + 4]
            if group in remaining:
                hits += 1
                remaining.remove(group)
    return hits


class EqualSizeTests(unittest.TestCase):
    def setUp(self):
        base = tempfile.TemporaryDirectory()
        self.addCleanup(base.cleanup)
        self.root = Path(base.name)
        self.seq = list(range(12))
        self.item = record("hidden-id", self.seq, self.seq, self.seq)

    def write(self, *items, name="rows.jsonl", bom=False):
        data = b"\xef\xbb\xbf\n" if bom else b""
        data += b"".join(json.dumps(row).encode() + b"\n" for row in items)
        path = self.root / name
        path.write_bytes(gzip.compress(data) if name.lower().endswith(".gz") else data)
        return path

    def test_order_crosses_selected_blocks_but_windows_stop(self):
        path = self.write(self.item)
        result = compare_budget(path, block_size=4, rounds=3, examples=1)
        self.assertEqual(result["blocks_per_output"], 3)
        self.assertEqual(result["units_per_output"], 12)
        self.assertEqual(result["windows_per_output"], 3)
        for output in result["outputs"]:
            self.assertEqual(output["ordered"]["mean"], 12)
            self.assertEqual(output["matched_windows"]["mean"], 3)
            self.assertEqual(output["untrimmed"]["matched_windows"], 9)
            self.assertEqual(output["ordered_vs_first"]["per_1000"], 0)
        self.assertNotIn("hidden-id", json.dumps(result))

    def test_repetitions_cannot_use_reference_occurrences_twice(self):
        path = self.write(record("repeat", [1] * 5, [1] * 15, [1] * 10))
        for output in compare_budget(path, block_size=5)["outputs"]:
            self.assertEqual(output["ordered"]["mean"], 5)
            self.assertEqual(output["matched_windows"]["mean"], 2)
            self.assertEqual(output["matched_windows"]["per_1000"], 500)
            self.assertEqual(output["untrimmed"]["matched_windows"], 2)

    def test_order_and_contiguous_matches_are_distinct(self):
        reverse = self.seq[8:] + self.seq[:8]
        first, other = compare_budget(self.write(record("a", self.seq, self.seq, reverse)),
                                      block_size=4)["outputs"]
        self.assertEqual(first["ordered"]["mean"], 12)
        self.assertEqual(other["ordered"]["mean"], 8)
        self.assertEqual(other["matched_windows"]["mean"], 3)
        self.assertEqual(other["ordered_vs_first"]["mean"], -4)

    def test_short_outputs_do_not_remove_rows_from_full_comparison(self):
        path = self.write(record("zero", self.seq, [], self.seq), record("tiny", self.seq, self.seq, [0, 1]))
        result = compare_budget(path, block_size=4, examples=3)
        self.assertEqual((result["documents"], result["eligible_documents"], result["excluded_documents"]),
                         (2, 0, 2))
        self.assertEqual(result["units_per_output"], 0)
        first, second = result["outputs"]
        self.assertEqual([first["empty_documents"], second["empty_documents"]], [1, 0])
        self.assertEqual([first["short_documents"], second["short_documents"]], [1, 1])
        self.assertEqual(second["untrimmed"]["ordered"], 14)
        self.assertEqual(first["untrimmed"]["ordered_per_1000_reference"], 500)
        self.assertIsNone(first["ordered"]["per_1000"])
        self.assertIsNone(second["matched_windows_vs_first"]["per_1000"])
        self.assertEqual(result["examples"][1]["ordered_per_1000"], [None, None])

    def test_count_ordered_outcomes_once_per_document(self):
        # The extra words in the full second output can improve coverage even
        # when its two sampled blocks contain fewer reference words on average.
        short = [1, 2, 3, 4]
        long = [1, 2, 95, 3, 4, 5]
        control = [1, 2, 3, 95]
        one = self.write(
            record("lower", self.seq, short, long),
            record("higher", self.seq, long, short),
            record("equal", self.seq, long, control),
            record("same", self.seq, short, short),
        )
        result = compare_budget(one, block_size=4, rounds=100, examples=0)
        first, other = [o["ordered_documents_vs_first"] for o in result["outputs"]]
        self.assertEqual(first["equal"]["same_retained"], 4)
        self.assertEqual(other["higher"]["less_retained"], 1)
        self.assertEqual(other["lower"]["more_retained"], 1)
        self.assertEqual(other["equal"]["less_retained"], 1)
        self.assertEqual(other["equal"]["same_retained"], 1)
        self.assertEqual([other[k]["documents"] for k in ("higher", "equal", "lower", "excluded")], [1, 2, 1, 0])
        self.assertEqual(result["examples"], [])
        self.assertNotIn("[1, 2, 95, 3, 4, 5]", json.dumps(result))

    def test_unavailable_comparisons_still_report_full_retention(self):
        one = self.write(record("partial", self.seq, [1, 2], self.seq, []))
        two = self.write(record("tiny", self.seq, self.seq, [], self.seq), name="other.jsonl")
        data = compare_budget(one, block_size=4, topics=[two], examples=2)
        self.assertEqual(data["eligible_documents"], 0)
        self.assertEqual([e["ordered_per_1000"] for e in data["examples"]], [[None] * 3] * 2)
        for i, output in enumerate(data["outputs"]):
            cells = output["ordered_documents_vs_first"]
            self.assertEqual(cells["excluded"]["documents"], 2)
            self.assertEqual(cells["equal"]["documents"], 0)
            for status, row in cells.items():
                for name, value in row.items():
                    self.assertEqual(value, sum(t["outputs"][i]["ordered_documents_vs_first"][status][name]
                                                for t in data["topics"]))
        split = data["outputs"][1]["ordered_documents_vs_first"]["excluded"]
        self.assertEqual(split, dict(documents=2, more_retained=1, same_retained=0, less_retained=1))

    def test_higher_mean_does_not_imply_more_winning_documents(self):
        dozen, few, miss = self.seq, self.seq[:4], [99] * 4
        a = self.write(record("long", dozen, dozen, [99] * len(dozen)))
        b = self.write(record("small", dozen, miss, few), record("small2", dozen, miss, few),
                       name="two.jsonl.gz")
        result = compare_budget(a, block_size=4, topics=[b], rounds=1)
        other = result["outputs"][1]
        self.assertLess(other["ordered_vs_first"]["mean"], 0)
        self.assertEqual(other["ordered_documents_vs_first"]["higher"]["more_retained"], 2)
        self.assertEqual(other["ordered_documents_vs_first"]["lower"]["less_retained"], 1)

    def test_sample_outcome_compares_means_and_not_majority_of_draws(self):
        # A tie on the first aligned pair and a one-unit difference on
        # the other alignment must not be recorded as a tie for the row.
        row = record("ends", self.seq, [1, 2, 3, 4], [1, 2, 3, 4, 90])
        result = compare_budget(self.write(row), block_size=4, rounds=3)
        out = result["outputs"][1]
        self.assertAlmostEqual(out["ordered_vs_first"]["mean"], -1 / 3)
        self.assertEqual(out["ordered_documents_vs_first"]["lower"]["same_retained"], 1)
        self.assertEqual(out["ordered_documents_vs_first"]["equal"]["documents"], 0)

    def test_repeated_draws_respect_alignment_and_occurrence_limits(self):
        reference = [0, 1, 2, 3, 4, 5, 6, 7]
        items = [0, 1, 2, 3] * 2 + [4, 5, 6, 7, 8]
        path = self.write(record("repeat", reference, reference, items))
        result = compare_budget(path, block_size=4, rounds=100, seed=81)
        ordered, windows = [], []
        for turn in range(100):
            draw = sorted(Random(81 + turn).sample(range(3), 2))
            offsets = [4 * j + turn % 2 for j in draw]
            parts = [items[i:i + 4] for i in offsets]
            ordered.append(longest(reference, parts[0] + parts[1]))
            windows.append(consecutive(reference, parts))
        for key, expected in (("ordered", ordered), ("matched_windows", windows)):
            actual = result["outputs"][1][key]
            self.assertEqual((actual["min"], actual["mean"], actual["max"]),
                             (min(expected), fmean(expected), max(expected)))

    def test_long_draws_preserve_order_before_and_after_the_first_gap(self):
        # Include selected indices on both sides of 255 and layouts with
        # long shared prefixes. Alternate the alignment on the three-unit tail.
        for available in (255, 256, 257):
            with self.subTest(blocks=available):
                count = available - 1
                reference = list(range(20))
                output = [99] * (4 * available + 3)
                for i, start in enumerate((0, 252, 256, 520, 4 * available - 1)):
                    output[start:start + 4] = reference[i * 4:i * 4 + 4]
                path = self.write(record("long", reference, [99] * (count * 4), output))
                actual = compare_budget(path, block_size=4, rounds=17, seed=10)["outputs"][1]
                ordered, windows = [], []
                for turn in range(17):
                    start = 3 * (turn % 2)
                    draw = sorted(Random(10 + turn).sample(range(available), count))
                    blocks = [output[start + j * 4:start + j * 4 + 4] for j in draw]
                    ordered.append(longest(reference, [v for b in blocks for v in b if v != 99]))
                    windows.append(consecutive(reference, blocks))
                for key, expected in (("ordered", ordered), ("matched_windows", windows)):
                    result = actual[key]
                    self.assertEqual((result["min"], result["mean"], result["max"]),
                                     (min(expected), fmean(expected), max(expected)))

    def test_both_end_alignments_and_odd_number_of_draws(self):
        path = self.write(record("tail", list(range(4)), list(range(6)), [9] * 6))
        a, b = compare_budget(path, block_size=4, rounds=3)["outputs"]
        self.assertEqual(a["ordered"]["min"], 2)
        self.assertEqual(a["ordered"]["max"], 4)
        self.assertAlmostEqual(a["ordered"]["mean"], 10 / 3)
        self.assertEqual(b["ordered_vs_first"]["min"], -4)
        self.assertEqual(b["ordered_vs_first"]["max"], -2)

    def test_pooled_and_equal_topic_weight_include_shortfall_counts(self):
        one = self.write(record("first", self.seq, self.seq, [90] * 12))
        two = self.write(record("second", self.seq, [90] * 4, self.seq[:4]), name="two.jsonl.gz")
        three = self.write(record("tiny", [4], [], [4]), name="tiny.jsonl")
        result = compare_budget(one, block_size=4, topics=[two, three], examples=2)
        self.assertEqual([out["ordered"]["per_1000"] for out in result["outputs"]], [750, 250])
        self.assertEqual([t["units_per_output"] for t in result["topics"]], [12, 4, 0])
        balanced = result["equal_topic_weight"]
        self.assertEqual([o["ordered_per_1000"] for o in balanced["outputs"]], [500, 500])
        self.assertEqual(balanced["outputs"][1]["ordered_vs_first_per_1000"], 0)
        self.assertEqual([balanced["eligible_topics"], balanced["excluded_topics"]], [2, 1])
        self.assertEqual([(row["topic"], row["line"]) for row in result["examples"]], [(1, 1), (2, 1)])
        empty = compare_budget(one, topics=[two])["equal_topic_weight"]
        self.assertIsNone(empty["outputs"][0]["ordered_per_1000"])
        self.assertEqual(empty["excluded_topics"], 2)

    def test_paired_random_draws_against_small_exhaustive_scores(self):
        rng = Random(123)
        for width in (4, 5, 7):
            items = []
            for i in range(12):
                def values(size):
                    return [rng.randrange(3) for _ in range(size)]
                items.append(record(str(i), values(22), values(26), values(23), values(15)))
            result = compare_budget(self.write(*items), block_size=width, seed=42, rounds=9, examples=12)
            ordered = [[0] * 9 for _ in range(3)]
            spans = [[0] * 9 for _ in range(3)]
            for i, data in enumerate(items):
                ref = data["reference"]
                count = min(len(t) // width for t in data["outputs"])
                for col, output in enumerate(data["outputs"]):
                    hits = []
                    for turn in range(9):
                        start = len(output) % width if turn % 2 else 0
                        parts = [output[j:j + width] for j in range(start, len(output) - width + 1, width)]
                        draw = Random(42 + 1000 * i + turn).sample(range(len(parts)), count)
                        selected = [parts[j] for j in sorted(draw)]
                        hits.append(longest(ref, sum(selected, [])))
                        ordered[col][turn] += hits[-1]
                        spans[col][turn] += consecutive(ref, selected)
                    self.assertAlmostEqual(result["examples"][i]["ordered_per_1000"][col],
                                           1000 * fmean(hits) / (count * width))
            for name, totals in (("ordered", ordered), ("matched_windows", spans)):
                for col, out in enumerate(result["outputs"]):
                    self.assertEqual(out[name]["mean"], fmean(totals[col]))
                    deltas = [item - base for item, base in zip(totals[col], totals[0], strict=True)]
                    pair = out[name + "_vs_first"]
                    self.assertEqual((pair["min"], pair["mean"], pair["max"]),
                                     (min(deltas), fmean(deltas), max(deltas)))

    def test_word_mode_unicode_whitespace_punctuation_and_case(self):
        path = self.write(record("é", "İzmir café 7 değil.", "İzmir\tcafe\u0301\n 7 değil.",
                                 "izmir café 7 değil"), name="sample.JSONL.GZ", bom=True)
        result = compare_budget(path, unit="words", block_size=4, examples=1)
        self.assertEqual(result["examples"][0]["line"], 2)
        self.assertEqual(result["examples"][0]["ordered_per_1000"], [1000, 500])
        self.assertEqual(result["outputs"][0]["matched_windows"]["mean"], 1)
        self.assertNotIn("café", json.dumps(result, ensure_ascii=False))

    def test_one_file_reproducibility_and_topic_order(self):
        record_a = record("a", self.seq, self.seq * 4, self.seq[:4])
        record_b = record("b", self.seq, self.seq, self.seq[::-1])
        p = self.write(record_a, record_b)
        q = self.write(record_b | {"id": "c"}, name="q.jsonl")
        options = dict(block_size=4, rounds=5, seed=0)
        alone = compare_budget(p, **options)
        merged = compare_budget(p, **options, topics=[q])
        reverse = compare_budget(q, **options, topics=[p])
        self.assertEqual(alone["outputs"], merged["topics"][0]["outputs"])
        self.assertEqual(merged["outputs"], reverse["outputs"])
        self.assertEqual(compare_budget(p, **options), alone)
        self.assertEqual(alone["examples"], [])

    def test_wrong_types_invalid_lengths_and_extra_keys(self):
        for bad in (True, None, "3", -1, 2**31, 3.0, [1], {}):
            with self.subTest(token=bad), self.assertRaises(ValueError):
                compare_budget(self.write(record("a", [bad], [1], [1])))
        for invalid in ([], "", None, ["ab"], [0] * 32769):
            with self.assertRaises(ValueError):
                compare_budget(self.write(record("a", invalid, [1], [2])))
        for bad_id in (" ", 42, None, "x" * 257, "\ud800"):
            with self.assertRaises(ValueError):
                compare_budget(self.write(self.item | {"id": bad_id}))
        for outputs in ([[]], [[], []] * 5, "ab", None, [[], "2"], [[], [0] * 32769]):
            with self.assertRaises(ValueError):
                compare_budget(self.write(self.item | {"outputs": outputs}))
        for item in (self.item | {"source": "x"}, 1, [], {}, None, self.item | {"reference": [float("nan")]}):
            with self.assertRaises(ValueError):
                compare_budget(self.write(item))
        for ref in (" ", "X " * 32769, "\ud800", [1]):
            with self.assertRaises(ValueError):
                compare_budget(self.write(record("a", ref, "a", "")), unit="words")

    def test_duplicate_id_and_column_count_across_files(self):
        p = self.write(self.item)
        with self.assertRaisesRegex(ValueError, "topic paths"):
            compare_budget(p, topics=str(p))
        for problem in (self.item, record("new", [1], [1], [], [])):
            q = self.write(problem, name="other.jsonl")
            with self.assertRaisesRegex(ValueError, "topic 2 on line 1"):
                compare_budget(p, topics=[q])
            with self.assertRaisesRegex(ValueError, "line 2"):
                compare_budget(self.write(self.item, problem, name="combined.jsonl"))

    def test_empty_invalid_bytes_duplicate_keys_and_compressed_limit(self):
        path = self.root / "pairs.jsonl.gz"
        for raw in (b"", b"\n  ", b"\xff", b"[", b"[" * 3000 + b"]" * 3000,
                    b'{"id":"a","id":"b","outputs":[[1],[1]],"reference":[1]}',
                    b" " * (8 * 1024 * 1024 + 1)):
            path.write_bytes(gzip.compress(raw))
            with self.assertRaises(ValueError):
                compare_budget(path)
        for bad in (b"", b"{}", gzip.compress(json.dumps(self.item).encode())[:-3]):
            path.write_bytes(bad)
            with self.assertRaisesRegex(ValueError, "gzip"):
                compare_budget(path)

    def test_option_validation_and_boundaries(self):
        path = self.write(self.item)
        for key, values in (("unit", ("chars", None)), ("block_size", (False, 3, 32769, 4.0)),
                            ("rounds", (True, 0, 201)), ("examples", (-1, 101, True)),
                            ("seed", (False, -1, 2**32))):
            for value in values:
                with self.subTest(option=key, value=value), self.assertRaises(ValueError):
                    compare_budget(path, **{key: value})
        upper = compare_budget(path, block_size=32768, rounds=200, examples=100, seed=2**32 - 1)
        self.assertEqual(upper["units_per_output"], 0)
        self.assertEqual(upper["seed"], 2**32 - 1)
        edge = record("top", [2**31 - 1] * 4, *[[2**31 - 1] * 4 for _ in range(8)])
        result = compare_budget(self.write(edge), block_size=4, rounds=1)
        self.assertEqual([o["ordered"]["mean"] for o in result["outputs"]], [4] * 8)

    def test_cli_has_no_source_text_and_no_partial_results(self):
        p = self.write(record("private-name", "north star shines tonight", "north star shines tonight", ""))
        q = self.write(record("other", "a b c d", "x y z w", "a b c d"), name="more.jsonl.gz")
        args = ["compare-budget", str(p), "--unit", "words", "--block-size", "4", "--topic", str(q),
                "--examples", "2", "--rounds", "2", "--seed", "8"]
        out, err = StringIO(), StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            self.assertEqual(main(args), 0)
        self.assertEqual(json.loads(out.getvalue()), compare_budget(
            p, unit="words", block_size=4, topics=[q], rounds=2, seed=8, examples=2))
        self.assertNotIn("private-name", out.getvalue())
        self.assertNotIn("north", out.getvalue())
        self.assertEqual(err.getvalue(), "")
        self.write(record("private-name", "secret", "secret", "secret"), name=q.name)
        out = StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            self.assertEqual(main(args), 1)
        self.assertEqual(out.getvalue(), "")
        self.assertNotIn("private-name", err.getvalue())
        self.assertNotIn("secret", err.getvalue())
