"""Sentence repetition fixtures exercise both changed and unchanged meaning."""

import unittest

from klaryon import inspect_repetition


SENTENCE = "The archive opens its reading room every morning."


class RepetitionTests(unittest.TestCase):
    def test_exact_copy_offsets_skip_unrelated_sentences(self):
        text = f"Café patrons waited. {SENTENCE} A bell rang. {SENTENCE} We left."
        match, = inspect_repetition(text)
        self.assertEqual(match.rule, "sentence_copy")
        self.assertEqual((match.source_start, match.start),
                         (text.index(SENTENCE), text.rindex(SENTENCE)))
        self.assertEqual(text[match.source_start:match.source_end], SENTENCE)
        self.assertEqual(text[match.start:match.end], SENTENCE)

    def test_short_refrains_are_preserved(self):
        short = "The archive opens its doors every morning."
        self.assertEqual(inspect_repetition(f"{short} {short}"), ())

    def test_only_later_copies_are_marked(self):
        text = " ".join([SENTENCE] * 3)
        matches = inspect_repetition(text)
        self.assertEqual([m.start for m in matches], [len(SENTENCE) + 1, 2 * (len(SENTENCE) + 1)])
        self.assertTrue(all(m.source_end < m.start for m in matches))

    def test_window_counts_intervening_sentences_even_when_too_short_to_match(self):
        for gap, expected in ((7, 1), (8, 0)):
            between = " ".join(f"Part {i} ends." for i in range(gap))
            with self.subTest(gap=gap):
                self.assertEqual(len(inspect_repetition(f"{SENTENCE} {between} {SENTENCE}")), expected)

    def test_introductory_comma_variants_preserve_both_ranges(self):
        for intro in ("However", "For example", "In addition"):
            with self.subTest(intro=intro):
                first = f"{intro}, {SENTENCE.lower()}"
                second = f"{intro} {SENTENCE.lower()}"
                text = f"{first} {second}"
                match, = inspect_repetition(text)
                self.assertEqual(match.rule, "sentence_variant")
                self.assertEqual(text[match.source_start:match.source_end], first)
                self.assertEqual(text[match.start:match.end], second)

    def test_typographic_variants(self):
        first = "The archive doesn't open its reading room on Sundays."
        for second in (first.replace("'", "’"), first.replace("its ", "its   "),
                       first.replace("The ", "the ")):
            with self.subTest(second=second):
                match, = inspect_repetition(f"{first} {second}")
                self.assertEqual(match.rule, "sentence_variant")

    def test_numbers_dates_and_units_are_significant(self):
        first = "The station recorded 12.5 mm of rain in March 2025."
        for old, new in (("12.5", "125"), ("2025", "2026"), ("mm", "cm"), ("March", "May")):
            with self.subTest(change=new):
                self.assertFalse(inspect_repetition(f"{first} {first.replace(old, new)}"))

    def test_negation_and_intent_are_significant(self):
        first = "The reading room will reopen to the public next month."
        for second in (first.replace("will", "will not"), first.replace("will", "might"),
                       first.replace("reopen", "close"), first.replace(".", "?")):
            with self.subTest(second=second):
                self.assertFalse(inspect_repetition(f"{first} {second}"))

    def test_acronyms_do_not_collapse_into_common_words(self):
        first = "The team sent US researchers the updated map this morning."
        self.assertFalse(inspect_repetition(first + " " + first.replace("US", "us")))

    def test_word_order_matters_even_with_identical_vocabulary(self):
        first = "The teacher gave the student a book after class."
        second = "The student gave the teacher a book after class."
        self.assertFalse(inspect_repetition(f"{first} {second}"))

    def test_inline_code_and_quoted_material_are_protected(self):
        for literal in ("`run()`", '"run"'):
            text = f"The manual uses {literal} to explain the final step in detail."
            with self.subTest(literal=literal):
                self.assertFalse(inspect_repetition(f"{text} {text}"))

    def test_literal_spans_protect_both_source_and_target(self):
        text = f"{SENTENCE} {SENTENCE}"
        for start in (text.index("archive"), text.rindex("archive")):
            with self.subTest(start=start):
                spans = ((start, start + len("archive")),)
                self.assertFalse(inspect_repetition(text, literal_spans=spans))
