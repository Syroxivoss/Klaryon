"""Sentence order signals, abstention and the local swap diagnostic."""

from dataclasses import asdict
from itertools import permutations
import json
import unittest

from klaryon import inspect_coherence
from klaryon.coherence import score_sentences


CHAIN = (
    "The library received a new collection of books.",
    "The books included a rare atlas of Japan.",
    "The atlas contained a map of Kyoto.",
    "The map showed the old roads through Kyoto.",
)


class CoherenceTests(unittest.TestCase):
    def test_reversal_is_invisible_to_overlap_but_changes_directional_scores(self):
        original = score_sentences(list(CHAIN))
        reverse = score_sentences(list(reversed(CHAIN)))
        self.assertEqual(original["overlap"], reverse["overlap"])
        for method in ("links", "combined"):
            self.assertGreater(original[method], reverse[method])

    def test_nonadjacent_introductions_contribute_without_neighbor_overlap(self):
        order = ["The museum acquired a bronze medal.", "Rain fell in the valley.",
                 "Birds flew over a hill.", "The medal bore two crossed swords."]
        original = score_sentences(order)
        reverse = score_sentences(order[::-1])
        self.assertEqual(original["links"], 0)
        self.assertEqual(reverse["links"], 0)
        self.assertGreater(original["combined"], reverse["combined"])

    def test_explicit_order_can_help_without_shared_terms(self):
        order = ["First, cut a wide strip of paper.", "Next, fold the corners inward.",
                 "Then, apply glue to the edges.", "Finally, place it in a box."]
        self.assertIsNone(score_sentences(order)["links"])
        self.assertGreater(score_sentences(order)["combined"], score_sentences(order[::-1])["combined"])

    def test_swap_points_to_the_middle_pair_without_emitting_any_terms(self):
        text = " ".join([CHAIN[0], CHAIN[2], CHAIN[1], CHAIN[3]])
        review = inspect_coherence(text)
        self.assertEqual(review.best_swap, (1, 2))
        self.assertGreater(review.better_swaps, 0)
        self.assertEqual(review.linked_neighbors, 1)
        self.assertNotIn("atlas", json.dumps(asdict(review)).lower())
        self.assertIsNone(inspect_coherence(" ".join(CHAIN)).best_swap)

    def test_swap_counts_match_independent_rescoring_for_every_permutation(self):
        for order in permutations(CHAIN):
            report = inspect_coherence(" ".join(order))
            self.assertEqual(report.status, "scored")
            self.assertEqual(report.score, score_sentences(list(order))["combined"])
            self.assertTrue(0 <= report.score <= 1)
            alternative = []
            for index in range(3):
                changed = list(order)
                changed[index:index+2] = changed[index:index+2][::-1]
                alternative.append(score_sentences(changed)["combined"])
            better = sum(s > report.score + 1e-12 for s in alternative)
            ties = sum(abs(s - report.score) <= 1e-12 for s in alternative)
            self.assertEqual((report.better_swaps, report.tied_swaps), (better, ties))
            if better:
                a, b = report.best_swap
                self.assertEqual(b, a + 1)
                self.assertAlmostEqual(alternative[a], max(alternative))
            else:
                self.assertIsNone(report.best_swap)

    def test_no_evidence_is_distinct_from_zero(self):
        order = ["The fox ran in circles.", "A stone rolled downhill.",
                 "Rain soaked the field.", "Bells rang at noon."]
        report = inspect_coherence(" ".join(order))
        self.assertEqual(report.status, "no_order_signal")
        self.assertIsNone(report.score)
        self.assertEqual(score_sentences(order)["overlap"], 0)

    def test_structural_limits_and_language_screen(self):
        text = " ".join(CHAIN)
        for value, reason in [
            ("", "too_short"), (" ".join(CHAIN[:3]), "too_short"),
            ("x" * 32769, "too_long"), ("x" * 4097 + text, "too_long"),
            (" ".join(CHAIN * 9), "too_long"), (text[:-1], "fragment"),
            (text + " " + CHAIN[0].upper(), "repeated_sentence"),
            (text + "\n\n" + text, "multiple_paragraphs"),
            ("Lights faded. Lamps flickered. Shadows vanished. Trains stopped.", "language_screen"),
        ]:
            with self.subTest(reason=reason):
                report = inspect_coherence(value)
                self.assertEqual(report.status, reason)
                self.assertIsNone(report.score)

    def test_protected_material_and_masked_contacts(self):
        text = " ".join(CHAIN)
        for item in ('"atlas"', '“atlas”', chr(96) + "atlas" + chr(96),
                     "reader@example.org", "[EMAIL]", "[IP]", "192.0.2.7", "https://example.org"):
            with self.subTest(item=item):
                self.assertEqual(inspect_coherence(text.replace("atlas", item)).status, "protected")
        self.assertEqual(inspect_coherence(text, literal_spans=((4, 11),)).status, "protected")

    def test_whitespace_and_decimals_do_not_shift_the_comparison(self):
        text = " ".join(CHAIN).replace("a new", "a 3.5 kg")
        report = inspect_coherence(text)
        self.assertEqual(report.sentences, 4)
        self.assertEqual(inspect_coherence("  " + text.replace(" ", "  ") + "  "), report)
