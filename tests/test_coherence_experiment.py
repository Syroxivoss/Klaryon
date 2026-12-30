"""Synthetic sentence order tests with independent stand-in scoring functions."""

import json
from pathlib import Path
import unittest
from unittest.mock import patch

from experiments import coherence as exp
from klaryon.types import Block


_TEXT = ("The archivist found a key. The key was rusty. "
         "She put it in the box. The box closed with a click.")


def _constant(sentences):
    return {"overlap": 1, "links": None, "combined": 1}


class OrderExperimentTests(unittest.TestCase):
    def test_controls_preserve_sentences_and_do_not_depend_on_input_position(self):
        calls = []

        def inspect(sentences):
            calls.append(sentences)
            return _constant(sentences)

        other = _TEXT.replace("archivist", "librarian")
        report = exp.measure([("book", _TEXT), ("book", other)], inspect)
        first, reverse, swap, shuffled = calls[:4]
        self.assertEqual(reverse, first[::-1])
        self.assertEqual(swap, [first[0], first[2], first[1], first[3]])
        self.assertCountEqual(first, shuffled)
        self.assertNotIn(shuffled, [first, reverse, swap])
        self.assertEqual(len(calls), 8)
        calls.clear()
        self.assertEqual(exp.measure([("book", other), ("book", _TEXT)], inspect), report)
        self.assertEqual(calls[4:], [first, reverse, swap, shuffled])
        for control in report["controls"].values():
            self.assertEqual(control["overlap"]["ties"], 2)
            self.assertEqual(control["links"]["abstentions"], 2)
            self.assertEqual(control["combined"]["host_macro"], 0.5)

    def test_every_skip_is_counted_once_and_examples_remain_private(self):
        examples = [
            _TEXT, _TEXT.upper().replace(" ", "  "), "The door opened.",
            _TEXT[:-1], "Lamps flickered. Shadows vanished. Bells rang. Clocks stopped.",
            _TEXT + " The key was rusty.", _TEXT.replace("key", "reader@example.org"),
            _TEXT.replace("key", '"key"'), Block(_TEXT, literal_spans=((0, 3),)),
            Block(_TEXT, region="nav"), "x" * 32769, "x" * 4097 + " " + _TEXT,
        ]
        report = exp.measure((("private-id", v) for v in examples), _constant)
        self.assertEqual(report["eligible"], 1)
        self.assertEqual(report["paragraphs"], len(examples))
        self.assertEqual(report["skipped"], {
            "duplicate": 1, "sentence_count": 1, "fragment": 1, "language_screen": 1,
            "repeated_sentence": 1, "contact": 1, "literal": 2, "peripheral": 1,
            "long_paragraph": 1, "long_sentence": 1,
        })
        for fragment in ("private-id", "archivist", "reader@"):
            self.assertNotIn(fragment, json.dumps(report))

    def test_host_weighting_includes_ties_and_missing_scores(self):
        # Original and three variants for each row. Hosts have unequal sizes.
        values = iter([1, 0, 0, 0, 1, None, 1, 1, 0, 1, 1, 1])

        def inspect(sentences):
            return {"overlap": 0, "links": None, "combined": next(values)}

        report = exp.measure([("a", _TEXT), ("a", _TEXT.replace("rusty", "red")),
                              ("b", _TEXT.replace("rusty", "blue"))], inspect)
        control = report["controls"]["reverse"]["combined"]
        self.assertEqual(control, {"wins": 1, "losses": 1, "ties": 0, "abstentions": 1,
                                   "host_macro": 0.375})
        self.assertEqual(report["controls"]["shuffle"]["combined"]["host_macro"], 0.375)
        self.assertEqual(exp._outcome(None, 0.5), "abstentions")
        self.assertEqual(exp._outcome(0.5, 0.5 + 1e-15), "ties")
        with self.assertRaises(ValueError):
            exp._outcome(float("nan"), 0.5)

    def test_web_split_separates_hosts_and_counts_pages_without_paragraphs(self):
        pages = {str(n): {"url": f"https://host{n}.example.org/"} for n in range(10)}
        with patch.object(exp, "load_fixture", return_value=(pages, {})), \
                patch.object(exp, "_read_page", return_value="<h1>Only a header</h1>") as read:
            for split in ("dev", "test"):
                result = exp.evaluate(Path("."), split, _constant)
                keys = {k for k, v in pages.items() if exp.split_id(exp.host_key(v["url"])) == split}
                self.assertEqual({c.args[1] for c in read.call_args_list}, keys)
                self.assertEqual(result["hosts"], len(keys))
                self.assertEqual(result["eligible_hosts"], 0)
                self.assertIsNone(result["controls"]["reverse"]["combined"]["host_macro"])
                read.reset_mock()
            with self.assertRaises(ValueError):
                exp.evaluate(Path("."), "all", _constant)
