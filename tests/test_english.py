"""Synthetic regression cases only. These texts are not used in training."""

from __future__ import annotations

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from klaryon import filter_document, inspect_english
from klaryon.pipeline import run


def review(source: str, html: bool = False):
    return filter_document(source, mode="english", input_format="html" if html else "text")


class EnglishSignals(unittest.TestCase):
    def test_explainable_flags(self):
        cases = {
            "She go to work.": "subject_agreement",
            "On Tuesday, they is here.": "subject_agreement",
            "The children has a dog.": "plural_agreement",
            "My friends found a an empty bag.": "stacked_determiners",
            "I saw the the moon.": "repeated_function_word",
            "We waited for a hour.": "article_sound",
            "They bought an car.": "article_sound",
            "There are many student.": "determiner_number",
            "He took this books.": "determiner_number",
            "He very much likes to walk, but he did not went today.": "auxiliary_verb",
            "The workers can goes home.": "auxiliary_verb",
            "He has went home.": "participle",
            "They want to goes tomorrow.": "infinitive",
            "They are went to school.": "copula_verb",
            "They not like the rain.": "missing_auxiliary",
            "She happy with the result.": "missing_copula",
            "It was more easier.": "double_comparative",
            "It is are ready.": "verb_sequence",
            "He took the book from the.": "unfinished_phrase",
            "The young child running because the bell rang.": "progressive_fragment",
            "we left the building,then took the train.": "combined_surface",
        }
        for text, name in cases.items():
            with self.subTest(text=text):
                self.assertIn(name, {x.rule for x in inspect_english(text)})

    def test_subject_and_verb_with_an_intervening_adverb(self):
        for text in ("She often go home.", "I never eats here.", "They usually has time.",
                     "We really wants to help.", "It still work.", "He rarely write."):
            with self.subTest(text=text):
                self.assertEqual([f.rule for f in inspect_english(text)], ["subject_agreement"])

    def test_review_a_few_unambiguous_opening_patterns(self):
        cases = {
            "My sister have a car.": "singular_agreement",
            "The teacher are busy.": "singular_agreement",
            "Our friends has returned.": "plural_agreement",
            "Children is waiting outside.": "plural_agreement",
            "There is several teachers in the room.": "existential_agreement",
            "There were a student at the door.": "existential_agreement",
            "She very happy with her work.": "missing_copula",
            "They can walking home.": "auxiliary_verb",
            "Can he goes home?": "auxiliary_verb",
            "Did you went home?": "auxiliary_verb",
            "Does they like the book?": "subject_agreement",
            "They going home.": "progressive_fragment",
            "We writed a letter.": "irregular_past",
        }
        for text, expected in cases.items():
            with self.subTest(text=text):
                self.assertEqual([f.rule for f in inspect_english(text)], [expected])

    def test_opening_rules_skip_embedded_clauses_and_questions(self):
        for text in (
            "Does he often go home?", "Did she saw the wood?", "Did he found the school?",
            "Can she always have a seat?", "She often read to us as a child.",
            "She really need not ask.", "I suggest she always leave early.",
            "I would rather she go.", "We’d rather he leave now.",
            "They helped it really work.", "I consider it very important.",
            "You busy yourself with work.", "We busy ourselves with the garden.",
            "You really ready the boats quickly.", "I really like my job.",
            "You going home?", "You running the show is fine.", "They can be working.",
            "They are walking to school.", "We working people need a break.",
            "I wish my friend were here.", "We ask that the student do the work.",
            "The teacher and a friend are here.", "The school have changed the rules.",
            "There are a few boys here.", "There are a teacher and two boys here.",
            "There are a hundred students.", "There are a number of choices.",
            "The color of the cars is unusual.", "Three days is enough.",
            "A people is a nation.", "My friend, were she here, would agree.",
        ):
            with self.subTest(text=text):
                self.assertFalse(inspect_english(text))

    def test_opening_checks_stop_at_punctuation_capitals_and_literals(self):
        for text in (
            'The writer quotes "She often go home."',
            "She, often away, comes here on Fridays.",
            "She often “runs” to make the train.", "The Teacher Has a Message.",
            "My teacher—were she here—would agree.", "I see. They work here.",
        ):
            with self.subTest(text=text):
                self.assertFalse(inspect_english(text))
        self.assertFalse(inspect_english("I really likes this.", literal_spans=((2, 8),)))

    def test_opening_checks_preserve_offsets_and_adjacent_prose(self):
        text = "The store opened early. My sister have a ticket. We walked in."
        kept = "The store opened early.\n\nWe walked in."
        self.assertEqual(filter_document(text).text, text)
        result = review(text)
        self.assertEqual(result.text, kept)
        span, = result.decisions[0].review_spans
        self.assertEqual((text[span.start:span.end], span.rules),
                         ("My sister have a ticket.", ("singular_agreement",)))
        html = "<p>She is ready. <code>They can walking.</code> We writed it.</p>"
        self.assertEqual(review(html, True).text, "She is ready. They can walking.")

    def test_common_exceptions(self):
        for text in (
            "She has had enough.", "She had had time to rest.",
            "I think that that idea will work.", "Does she go there?",
            "Can she help today?", "If he were here, I would tell him.",
            "The color of the books is red.", "We made it work.",
            "I watched the boy running while you worked.",
            "The child is running because it is late.",
            "They started running because it was cold.",
            "We have an hour, a university and an honest answer.",
            "The news is good.", "Read the A train schedule.", "An MRI takes time.",
            "We are ready. This is a great opportunity.",
            "The sunrise tastes like a triangle.",
        ):
            with self.subTest(text=text):
                self.assertFalse(inspect_english(text))

    def test_weak_signals_are_not_enough_individually(self):
        for text in (
            "we left the building and took the train.",
            "We left the building,then took the train.",
            "We study alot to prepare for the exam.",
        ):
            self.assertFalse(inspect_english(text), text)

    def test_several_symptoms_produce_one_range_per_sentence(self):
        sentence = "She go to the the station."
        result = review(sentence).decisions[0]
        self.assertEqual(result.action, "review")
        self.assertEqual(len(result.review_spans), 1)
        self.assertEqual(set(result.review_spans[0].rules),
                         {"subject_agreement", "repeated_function_word"})

    def test_no_crossing_punctuation_or_protected_material(self):
        for text in (
            'The guide quotes "She go" to illustrate a mistake.',
            "The guide quotes ‘They is ready’ today.",
            "A reference to the command " + chr(96) + "she go" + chr(96) + " is included.",
            "Does she go? Yes, she does.",
            "Our example is 'She go home.'",
        ):
            self.assertFalse(inspect_english(text), text)
        with self.assertRaises(ValueError):
            inspect_english("short", literal_spans=((1, 12),))

    def test_ambiguous_modal_nouns_and_subjunctives(self):
        for text in ("May is a lovely month.", "His will was signed yesterday.",
                     "The old can was empty.", "I suggest she go home.",
                     "They insist he leave at once."):
            self.assertFalse(inspect_english(text), text)

    def test_retain_previous_sentence_with_nontrivial_boundary(self):
        for intro in ('She said, "I am fine."', "The link is https://example.org.",
                      "He went to the U.S.", "The train left at 8 p.m."):
            self.assertEqual(review(intro + " She go home.").text, intro)
        self.assertEqual(review("<p>He said <q>We have arrived.</q> She go home.</p>", True).text,
                         "He said We have arrived.")

    def test_offsets_identify_only_the_suspicious_sentence(self):
        text = "Dr. Lee paid 5.75. She go home! We waited."
        hit, = inspect_english(text)
        self.assertEqual(text[hit.start:hit.end], "She go home!")
        result = review(text)
        self.assertEqual(result.text, "Dr. Lee paid 5.75.\n\nWe waited.")
        self.assertEqual(result.decisions[0].action, "partial")

    def test_preserve_good_context_on_either_side(self):
        good = "The bus leaves at noon."
        bad = "They is leaving."
        for value in (good + " " + bad, bad + " " + good):
            self.assertEqual(review(value).text, good)
        self.assertEqual(review(bad + " She go outside.").text, "")

    def test_structural_decisions_take_priority(self):
        html = "<nav>She go home.</nav><h2>She go home.</h2><blockquote>She go home.</blockquote>"
        html += "<pre>She go home.</pre><table><tr><td>She go home.</td></tr></table>"
        result = review(html, True)
        self.assertEqual(result.decisions[0].action, "drop")
        self.assertFalse(any(d.review_spans for d in result.decisions))

    def test_repeated_words_inside_and_outside_literal_elements(self):
        html = "<p><q>They is here.</q> Good example. They is here. Another example.</p>"
        result = review(html, True)
        self.assertEqual(result.text, "They is here. Good example.\n\nAnother example.")
        self.assertEqual(len(result.decisions[0].review_spans), 1)

    def test_offsets_after_contact_masking_and_unicode_normalization(self):
        result = review("<p>Cafe\u0301 supplies info@example.org. The example "
                        "<code>She go</code> is verbatim. They is late.</p>", True)
        self.assertEqual(result.text, "Café supplies [EMAIL]. The example She go is verbatim.")
        block = result.decisions[0].block
        start, end = block.literal_spans[0]
        self.assertEqual(block.text[start:end], "She go")
        span, = result.decisions[0].review_spans
        self.assertEqual(block.text[span.start:span.end], "They is late.")

    def test_default_behavior_is_retained_for_earlier_experiments(self):
        text = "We start here. She go home."
        self.assertEqual(filter_document(text).text, text)
        self.assertEqual(review(text).text, "We start here.")

    def test_newline_sentences_and_empty_input(self):
        self.assertEqual(inspect_english(""), ())
        self.assertEqual(inspect_english("   "), ())
        self.assertEqual(review("She go home.\n\nThey can write.").text, "They can write.")

    def test_pipeline_logs_numeric_ranges_not_raw_text(self):
        with TemporaryDirectory() as temp:
            path = Path(temp) / "pages.jsonl"
            out = path.parent / "result"
            text = "She go home. Good context. They is at reader@example.org."
            row = json.dumps({"id": "doc", "text": text})
            path.write_text(row + "\n", encoding="utf-8")
            summary = run(path, out, mode="english")
            review_lines = (out / "review.jsonl").read_text(encoding="utf-8").splitlines()
            self.assertEqual([json.loads(x)["text"] for x in review_lines],
                             ["She go home.", "They is at [EMAIL]."])
            self.assertEqual(summary["sentences_for_review"], 2)
            self.assertEqual(summary["english_rules"]["subject_agreement"], 2)
            self.assertEqual(summary["blocks_before_dedup"], {"partial": 1})
            clean = json.loads((out / "clean.jsonl").read_text(encoding="utf-8"))
            self.assertEqual(clean["text"], "Good context.")
            audit = (out / "audit.jsonl").read_text(encoding="utf-8")
            self.assertNotIn("She go", audit)
            self.assertNotIn("reader@", audit)
            self.assertEqual(len(json.loads(audit)["blocks"][0]["review_spans"]), 2)
