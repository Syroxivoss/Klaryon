"""Case conversion must not add word boundaries to a source sentence."""

import re
import unicodedata
import unittest

from klaryon import filter_document
from klaryon.coherence import inspect_coherence
from klaryon.quality import _WORDS, _observe
from klaryon.sentences import folded_words
from klaryon.types import Block


class FoldedWordsTests(unittest.TestCase):
    def test_dotted_i_does_not_add_a_word(self):
        for word in ("İstanbul", "İzmir'de", "I\u0307zmir’de", "GİDİYOR", "ǰurnal", "αΐδιος"):
            with self.subTest(word=word):
                text = word + " şimdi çok güzel görünüyor."
                before = unicodedata.normalize("NFC", text)
                row = _observe(Block(text), True)
                self.assertEqual(row.block.text, before)
                self.assertEqual(row.words, 5)
                self.assertEqual(row.flags, ("short",))
                self.assertEqual(filter_document(text, mode="baseline").text, "")
                self.assertEqual(filter_document(text).text, before)
                longer = text.replace("şimdi", "bu sabah")
                self.assertEqual(_observe(Block(longer), True).words, 6)
                self.assertTrue(filter_document(longer, mode="baseline").text)

    def test_short_and_long_paths_agree_on_case_and_boundaries(self):
        for text in ("ASCII don't 123", "Straße Μάιος O’Neil", "İzmir I\u0307zmir ǰurnal", "GİDİYOR"):
            single = [word.casefold() for word in unicodedata.normalize("NFC", text).split()]
            for n in (1, 35000 // len(text) + 1):
                with self.subTest(text=text, n=n):
                    self.assertEqual(folded_words((text + " ") * n, _WORDS), single * n)
        letters = re.compile(r"[^\W\d_]+")
        self.assertEqual(folded_words("İzmir 123", letters), ["i\u0307zmir"])

    def test_repetition_counts_whole_words(self):
        text = " ".join(["İstanbul", "İSTANBUL"] * 4)
        row = _observe(Block(text), True)
        self.assertEqual(row.words, 8)
        self.assertIn("repetitive", row.flags)
        self.assertEqual(filter_document(text).decisions[0].reasons, ("loop",))

    def test_html_and_literal_offsets_survive_case_expansion(self):
        html = "<p>İstanbul’da bu hafta <code>İŞ</code> örneğini sınıfta kullandık.</p>"
        decision, = filter_document(html, input_format="html", article_body=True).decisions
        self.assertEqual(decision.kept_text, "İstanbul’da bu hafta İŞ örneğini sınıfta kullandık.")
        (a, b), = decision.block.literal_spans
        self.assertEqual(decision.kept_text[a:b], "İŞ")
        self.assertEqual(_observe(decision.block, True).words, 7)

    def test_a_name_does_not_create_an_english_term(self):
        text = ("The guest named {} arrived on time. A deal with partners went through. "
                "Several places were empty in May. One child smiled at us.")
        self.assertEqual(inspect_coherence(text.format("İdeal")).shared_terms, 0)
        self.assertEqual(inspect_coherence(text.format("Deal")).shared_terms, 1)

    def test_penultimate_caption_uses_the_original_word_boundaries(self):
        for name in ("İstanbul", "I\u0307stanbul", "İzmir"):
            for count, words in ((0, "bugün çok"), (2, "bugün çok daha")):
                with self.subTest(name=name, words=words):
                    middle = name + " " + words
                    parts = (name, middle, middle + " güzel.")
                    source = "WEBVTT\n\n" + "\n\n".join(
                        f"00:0{i}.000 --> 00:0{i + 1}.000\n{part}" for i, part in enumerate(parts)
                    )
                    result = filter_document(source, input_format="vtt", review_repeats=True)
                    previews = [d for d in result.decisions if d.reasons == ("subtitle_preview",)]
                    self.assertEqual(len(previews), count)
                    self.assertTrue(result.text.endswith(unicodedata.normalize("NFC", parts[-1])))

    def test_subtitle_normalization_leaves_the_retention_check_in_place(self):
        prefix = "I\u0307stanbul bugün çok daha"
        for ending, previews in ((" güzel.", 2), (" gü\u200bzel.", 0), (" 127.0.0.1.", 0)):
            with self.subTest(ending=ending):
                source = ("1\n00:00:00,000 --> 00:00:01,000\nİstanbul\n\n"
                          f"2\n00:00:01,000 --> 00:00:02,000\n{prefix}\n\n"
                          f"3\n00:00:02,000 --> 00:00:03,000\nİstanbul bugün çok daha{ending}")
                result = filter_document(source, input_format="srt", review_repeats=True)
                rows = [d.block.cues for d in result.decisions if d.reasons == ("subtitle_preview",)]
                self.assertEqual(rows, [(1, 1), (2, 2)][:previews])
                self.assertNotIn("127.0.0.1", result.text)
                if previews:
                    self.assertEqual(result.text, "İstanbul bugün çok daha güzel.")
