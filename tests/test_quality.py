"""Policy regression fixtures. No training or network requests."""

from collections import Counter
from itertools import product
import random
import unittest

from klaryon.quality import _repetitive, filter_blocks, filter_document, mask
from klaryon.types import Block

POLICIES = ("baseline", "combined")
PROSE = "Several careful observations can help us understand how the river changes during winter."


class PolicyComparisonTests(unittest.TestCase):
    def test_shortcuts_agree_with_full_counts_on_repeated_and_diverse_words(self):
        def reference(words):
            n = len(words)
            if n < 6:
                return False
            if max(Counter(words).values()) >= 0.60 * n:
                return True
            triples = set(zip(words, words[1:], words[2:]))
            return n >= 12 and len(triples) < 0.42 * (n - 2)

        for length in range(6, 14):
            for items in product(("red", "blue"), repeat=length):
                self.assertEqual(_repetitive(items), reference(items))
        rng = random.Random(7940)
        for n in (6, 10, 11, 12, 17, 52, 499, 4096, 4097, 8200):
            for size in (1, 3, 20, n // 2, n):
                alphabet = [str(i) for i in range(size)]
                for items in (rng.choices(alphabet, k=n), [alphabet[i % size] for i in range(n)]):
                    self.assertEqual(_repetitive(items), reference(items))

    def test_empty_and_invalid_options(self):
        self.assertEqual(filter_document("").text, "")
        self.assertEqual(filter_blocks([]).decisions, ())
        with self.assertRaises(ValueError):
            filter_document("sample", mode="unknown")
        with self.assertRaises(ValueError):
            filter_document("sample", input_format="pdf")

    def test_same_observations_but_different_handling_of_structure(self):
        html = (
            "<article><h2>Day one</h2>"
            f"<p>{PROSE}</p>"
            "<ul><li>Data</li></ul><blockquote>How?</blockquote>"
            "<pre>if ready:\n    run()</pre></article>"
        )
        base = filter_document(html, input_format="html", mode="baseline")
        merged = filter_document(html, input_format="html", mode="combined")
        self.assertEqual([d.evidence for d in base.decisions], [d.evidence for d in merged.decisions])
        self.assertIn("short", base.decisions[0].evidence)
        self.assertIn("no_terminal", base.decisions[0].evidence)
        self.assertEqual(base.text, PROSE)
        self.assertEqual(
            merged.text, f"Day one\n\n{PROSE}\n\nData\n\nHow?\n\nif ready:\n    run()"
        )

    def test_single_mild_signal_is_not_a_proven_error(self):
        no_stop = PROSE.rstrip(".")
        self.assertEqual(filter_document(no_stop, mode="baseline").text, "")
        self.assertEqual(filter_document(no_stop).text, no_stop)

    def test_model_free_grammar_hint_requests_review_not_automatic_deletion(self):
        questionable = "She go to the city market on most days."
        result = filter_document(questionable + "\n\n" + PROSE)
        self.assertEqual([d.action for d in result.decisions], ["review", "keep"])
        self.assertIn("agreement_hint", result.decisions[0].evidence)
        self.assertEqual(result.text, PROSE)
        self.assertEqual(filter_document(questionable, mode="baseline").text, questionable)

    def test_context_matters_for_dialogue_and_questions(self):
        quote = "They was waiting at the bus stop."
        question = "Does she go to the city market?"
        result = filter_blocks([Block(quote, kind="quote"), Block(question)])
        self.assertEqual(result.text, quote + "\n\n" + question)
        for d in result.decisions:
            self.assertNotIn("agreement_hint", d.evidence)

    def test_only_independent_signals_add_up(self):
        result = filter_blocks([Block("Short note"), Block("Short note", region="aside")])
        self.assertEqual([d.action for d in result.decisions], ["review", "drop"])
        self.assertIn("position", result.decisions[1].reasons)
        self.assertIn("fragment", result.decisions[1].reasons)
        self.assertEqual(result.text, "")

    def test_code_format_and_suspicious_links(self):
        result = filter_blocks([
            Block("    x = '-------'", kind="code", region="article"),
            Block("Download", kind="list", link_ratio=1.0, region="article"),
            Block("Read more", region="article"),
            Block("Shown only after review", kind="code", region="aside"),
        ])
        self.assertEqual([d.action for d in result.decisions], ["keep", "review", "drop", "review"])
        self.assertEqual(result.text, "    x = '-------'")

    def test_navigation_and_invalid_text_precede_policy_specific_rules(self):
        for mode in POLICIES:
            with self.subTest(mode=mode):
                result = filter_blocks([
                    Block(PROSE, region="nav"),
                    Block("bad\x00text", kind="code"),
                    Block("\ufffd\ufffd\ufffd damaged."),
                    Block("    "),
                    Block(PROSE, region="article"),
                ], mode=mode)
                self.assertEqual([d.action for d in result.decisions], ["drop"] * 4 + ["keep"])
                self.assertEqual(result.text, PROSE)

    def test_repetitive_sentences_and_repeated_phrases(self):
        for mode in POLICIES:
            with self.subTest(mode=mode):
                result = filter_blocks([
                    Block("More more more more more information."),
                    Block(" ".join(["buy this now"] * 6) + "."),
                    Block(PROSE),
                ], mode=mode)
                self.assertEqual(result.text, PROSE)
                for d in result.decisions[:2]:
                    self.assertIn("repetitive", d.evidence)

    def test_duplicate_after_unicode_normalization(self):
        original = "The café next door opens before six."
        variant = "The cafe\u0301 next door opens be\u200bfore six."
        for mode in POLICIES:
            with self.subTest(mode=mode):
                result = filter_blocks([Block(original), Block(variant)], mode=mode)
                self.assertEqual(result.text, original)
                self.assertIn("block_copy", result.decisions[-1].reasons)

    def test_review_does_not_hide_a_later_good_copy(self):
        result = filter_blocks([Block(PROSE, region="aside"), Block(PROSE, region="article")])
        self.assertEqual([d.action for d in result.decisions], ["review", "keep"])
        self.assertEqual(result.text, PROSE)


class MaskingTests(unittest.TestCase):
    def test_email_and_address_screens_are_independent(self):
        for text, expected, count in [
            ("Use one@example.org", "Use [EMAIL]", 1),
            ("For a test use 192.0.2.1", "For a test use [IP]", 1),
            ("one@example.org 192.0.2.1", "[EMAIL] [IP]", 2),
            ("A.B.C and 192.0.2 and 999.0.0.1", "A.B.C and 192.0.2 and 999.0.0.1", 0),
        ]:
            self.assertEqual(mask(text), (expected, count))

    def test_defaults_mask_decisions_for_all_actions(self):
        contact = "test+demo@example.invalid"
        address = "192.0.2.1"
        source = f"Write to {contact} about the sample host {address}."
        for mode in POLICIES:
            with self.subTest(mode=mode):
                result = filter_blocks([
                    Block(source, region="footer"),
                    Block(source, region="aside"),
                    Block(source, region="article"),
                ], mode=mode)
                self.assertNotIn(contact, repr(result))
                self.assertNotIn(address, repr(result))
                self.assertEqual([d.masks for d in result.decisions], [2, 2, 2])
                self.assertEqual(result.text, "Write to [EMAIL] about the sample host [IP].")

    def test_explicit_mask_opt_out_is_propagated(self):
        source = "Please contact tests@example.invalid about the alpha version."
        result = filter_document(f"<article><p>{source}</p></article>",
                                 input_format="html", mask_contacts=False)
        self.assertEqual(result.text, source)
        self.assertEqual(result.decisions[0].masks, 0)

    def test_invalid_octets_and_escaped_contacts(self):
        result = filter_document(
            "<article><p>Version 999.1.2.3 was tested by a&#64;example.invalid.</p></article>",
            input_format="html",
        )
        self.assertEqual(result.text, "Version 999.1.2.3 was tested by [EMAIL].")
        self.assertEqual(result.decisions[0].masks, 1)


if __name__ == "__main__":
    unittest.main()
