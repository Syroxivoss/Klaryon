"""Check narrow character repair without normalizing intentional literals."""
import unittest
from unittest.mock import patch

from klaryon import filter_document, filter_markdown
from klaryon.html import _Blocks, extract_html


def _damaged(value: str, encoding: str = "latin1") -> str:
    return value.encode().decode(encoding)


def _text(html: str, *, math=False) -> str:
    return "\n".join(b.text for b in extract_html(html, article_body=True, preserve_math=math))


class EncodingTests(unittest.TestCase):
    def test_recover_turkish_before_nonbreaking_spaces_collapse(self):
        sentence = "Bugün yağış İstanbul’da ölçüldü. Sıcaklık öğleden sonra yüzde üç arttı."
        damaged = _damaged(sentence.replace(" ", "\xa0"))
        source = f"<article><p>{damaged}</p></article>"
        self.assertEqual(_text(source), sentence)
        answer = filter_document(source, input_format="html", article_body=True)
        self.assertEqual(answer.text, sentence)
        layout = filter_markdown(source)
        self.assertEqual(layout.body.text, sentence)
        self.assertIn(sentence, layout.markdown)
        self.assertNotIn(sentence, filter_document(source, input_format="html", mode="baseline").text)
        self.assertNotEqual(extract_html(source)[0].text, sentence)

    def test_confirm_across_text_nodes_and_entities(self):
        single = _damaged("’", "cp1252").replace("â", "&acirc;")
        dash = _damaged("—", "cp1252").replace("â", "&acirc;")
        source = f"<p>Here{single}s a record</p><p>It{single}s clear <i>{dash}</i> no change.</p>"
        self.assertEqual(_text(source), "Here’s a record\nIt’s clear — no change.")

    def test_preserve_readable_words_symbols_and_unrelated_languages(self):
        clean = "Âşık, Åland, Äpfel, São Paulo, İğde, Noël, ð, 量子, ⅓, € and 🤖."
        with patch("klaryon.html._Blocks", wraps=_Blocks) as make:
            self.assertEqual(_text("<article><p>" + clean + "</p></article>"), clean)
            self.assertEqual(make.call_count, 1)
        with patch("klaryon.html._Blocks", wraps=_Blocks) as make:
            self.assertEqual(_text(f"<p>{clean}</p><p>{_damaged('Çığ 🙂')}</p>"), clean + "\nÇığ 🙂")
            self.assertEqual(make.call_count, 2)

    def test_repeated_single_example_or_isolated_pair_does_not_vote(self):
        for literal in ("Ã©", "Ã© Ã±", "Ã© " * 12, "Â™ Ã± Â™"):
            self.assertEqual(_text(f"<p>{literal}</p>"), literal.strip())

    def test_hidden_math_and_literal_text_do_not_vote(self):
        marker = _damaged("é")
        for tag in ("code", "pre", "q", "kbd", "samp", "script", "style", "template", "sup", "sub",
                    "nav", "aside", "footer", "form", "button",
                    "span hidden", 'p style="display: none"', "math"):
            source = f"<{tag}>{_damaged('çöğş')}</{tag.split()[0]}><p>{marker}</p>"
            with self.subTest(tag=tag):
                self.assertEqual(_text(source).splitlines()[-1], marker)

    def test_confirmed_document_still_preserves_literal_regions(self):
        signal = _damaged("çöğş")
        sample = "Ã©"
        for literal in (f"<pre>{sample}</pre>", f"<code>{sample}</code>", f"<math><mi>{sample}</mi></math>",
                        f"<q>{sample}</q>", f"<sup>{sample}</sup>", f"<sub>{sample}</sub>",
                        f"$a = {sample}$", rf"\({sample}\)"):
            with self.subTest(literal=literal):
                value = _text(f"<p>{signal}</p><p>{literal}</p>", math=True)
                self.assertIn("çöğş", value)
                self.assertIn(sample, value)

    def test_numeric_entities_and_layout_restart(self):
        sentence = "The instrument’s reading changed during the test — it’s well above the initial value."
        encoded = "".join(c if c.isascii() else f"&#{ord(c)};" for c in _damaged(sentence, "cp1252"))
        source = f"<article><h1>Record</h1><p>{encoded}</p></article>"
        self.assertEqual(_text(source), "Record\n" + sentence)
        layout = filter_markdown(source)
        self.assertEqual(layout.markdown, "# Record\n\n" + sentence)
        self.assertEqual(layout.body, filter_document(source, input_format="html", article_body=True,
                                                      preserve_math=True))

    def test_control_values_and_invalid_sequences_are_unchanged(self):
        invalid = "ÃX â€Z ðÃÇ Â\x81 ï¿Ã ï¿½"
        self.assertEqual(_text(f"<p>{_damaged('İşçî')} {invalid}</p>"), "İşçî " + invalid)
