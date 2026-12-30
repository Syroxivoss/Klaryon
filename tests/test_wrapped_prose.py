"""Plain text wraps can resemble Markdown. Test the two layouts separately."""

import gzip
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from klaryon import filter_document
from klaryon.html import extract_text
from klaryon.types import Block


PAGE = "Page 2 of 7"
MENU = "Home | Products | Contact | Sign in"
TIME = "00:01:02,003 --> 00:01:06,200"


class WrappedProseTests(unittest.TestCase):
    def test_plain_lines_are_literal_but_markdown_stays_the_default(self):
        text = "# Title\n- Item\n2. More\n> Quote"
        self.assertEqual(extract_text(text), [Block("Title", "heading"), Block("Item", "list"),
                                              Block("More", "list"), Block("Quote", "quote")])
        self.assertEqual(extract_text(text, wrapped_prose=True), [
            Block("# Title", "heading"), Block("- Item", "list"),
            Block("2. More", "list"), Block("> Quote", "quote"),
        ])

    def test_standalone_marked_lines_preserve_their_prefixes_and_short_content(self):
        source = "# Monthly plan\n\n- North\n\n- West\n\n1. Friday\n2. Sunday\n\n> Near noon"
        for noise in (True, False):
            result = filter_document(source, review_noise=noise, wrapped_prose=True)
            self.assertEqual(result.text, source.replace("Friday\n", "Friday\n\n"))
            self.assertEqual([d.action for d in result.decisions], ["keep"] * 6)

    def test_dates_quantities_and_comparisons_survive_breaks(self):
        for first, rest in (
            ("The project began in", "2021. The archive reopened soon afterwards."),
            ("The deviation was", "- 5.2 kg in the first experiment."),
            ("The change was", "+ 18 percent over the previous reading."),
            ("Each sensor recorded", "> 30 degrees during the afternoon."),
            ("The next volume is", "# 12 in the complete series."),
            ("The readings were stable.", "Final reading 24 kPa"),
            ("The library will not", "Open its windows during the afternoon."),
        ):
            expected = first + " " + rest
            self.assertEqual(filter_document(first + "\n" + rest, wrapped_prose=True).text, expected)
            for labels in ((PAGE,), (MENU, PAGE), (TIME,), (MENU,)):
                source = "\r\n".join((first, *labels, rest))
                with self.subTest(expected=expected, labels=labels):
                    result = filter_document(source, wrapped_prose=True, review_noise=True)
                    self.assertEqual(result.text, expected)
                    self.assertEqual([d.block.text for d in result.decisions if d.action == "review"],
                                     list(labels))

    def test_fences_blank_lines_and_damaged_sentences_are_boundaries(self):
        text = f"First note ends here.\n{PAGE}\nSecond note ends here.\n\nA separate paragraph."
        result = filter_document(text, wrapped_prose=True, review_noise=True)
        self.assertEqual(result.text, "First note ends here. Second note ends here.\n\nA separate paragraph.")
        code = "    + 1\n" + PAGE + "\n    - 2"
        result = filter_document(f"Before.\n~~~\n{code}\n~~~\nAfter.",
                                 wrapped_prose=True, review_noise=True)
        self.assertEqual(result.text, "Before.\n\n" + code + "\n\nAfter.")
        self.assertEqual([d.block.kind for d in result.decisions], ["paragraph", "code", "paragraph"])
        damaged = "First useful sentence.\nUnreadable \ufffd \ufffd text.\nSecond useful sentence."
        result = filter_document(damaged, wrapped_prose=True, review_noise=True)
        self.assertEqual(result.text, "First useful sentence.\n\nSecond useful sentence.")

    def test_every_word_gap_in_measurements_conditions_and_dates(self):
        for original in (
            "The east gate will not open before 09:30 on 4 June 2028.",
            "The value rose from −2.5 °C to + 6.0 °C over twelve hours.",
            "Rapor 2020. Değişim - 4,7 kg oldu ve sınır aşılmadı.",
            "The library opens on Monday. Final entry at 17:45",
        ):
            words = original.split()
            for gap in range(1, len(words)):
                with self.subTest(original=original, gap=gap):
                    source = "\n".join((" ".join(words[:gap]), "Sayfa 5 / 9", " ".join(words[gap:])))
                    result = filter_document(source, wrapped_prose=True, review_noise=True)
                    self.assertEqual(result.text, original)
                    self.assertEqual([d.reasons for d in result.decisions if d.action == "review"],
                                     [("page_counter",)])

    def test_html_and_disabled_noise_review(self):
        html = f"<p>A paragraph.</p><p>{PAGE}</p><ul><li>Item</li></ul>"
        for review in (True, False):
            self.assertEqual(filter_document(html, input_format="html", review_noise=review),
                             filter_document(html, input_format="html", review_noise=review,
                                             wrapped_prose=True))
        text = f"The archive reopened in\n{PAGE}\n2021. The museum followed."
        self.assertIn(PAGE, filter_document(text, wrapped_prose=True).text)

    def test_compressed_records_both_passes_masking_duplication_and_offsets(self):
        first = "Write to person@example.org for a summary from"
        rest = "2021. She go home. The final reading was 19 kg."
        document = f"{first}\n{PAGE}\n{rest}"
        normal = f"{first} {rest}".replace("person@example.org", "[EMAIL]")
        rows = [{"id": str(i), "source": "group", "text": text}
                for i, text in enumerate((document, first + " " + rest))]
        rows.append({"id": "h", "html": "<main><h2>Appendix</h2></main>"})
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "docs.ndjson.gz"
            original = gzip.compress("".join(json.dumps(row) + "\n" for row in rows).encode())
            source.write_bytes(original)
            out = root / "out"
            proc = subprocess.run([
                sys.executable, "-B", "-m", "klaryon", "filter", str(source), "--out", str(out),
                "--wrapped-prose", "--review-noise", "--review-boilerplate", "--mode", "english",
                "--audit-corpus", "--audit-density",
            ], capture_output=True, check=True)
            summary = json.loads(proc.stdout)
            self.assertTrue(summary["wrapped_prose"])
            self.assertEqual(summary["duplicates"], {"exact": 1})
            self.assertEqual(summary["boilerplate"]["distinct_prose_documents"], 1)
            self.assertEqual(summary["corpus"]["documents"], 2)
            self.assertEqual(source.read_bytes(), original)

            def output(name):
                return [json.loads(s) for s in (out / name).read_bytes().splitlines()]

            self.assertEqual(output("clean.jsonl"), [
                {"id": "0", "text": normal.replace(" She go home. ", "\n\n")},
                {"id": "h", "text": "Appendix"},
            ])
            reviews = output("review.jsonl")
            self.assertEqual([r["text"] for r in reviews], [PAGE, "She go home.", "She go home."])
            for row in reviews[1:]:
                self.assertEqual(normal[row["start"]:row["end"]], row["text"])
            for path in out.iterdir():
                self.assertNotIn(b"person@", path.read_bytes())
