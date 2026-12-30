"""Examples of local extraction noise and nearby text that must survive."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from klaryon import filter_document, inspect_noise
from klaryon.pipeline import run


BEFORE = "The survey team returned to the village before sunset."
AFTER = "Each observer wrote a separate account of the visit."
PAGE = "Page 8 of 20"
TIME = "00:01:02,003 --> 00:01:06,200"
OCR = "R E S E A R C H"
MENU = "Home | Products | Contact | Sign in"
LINKS = "https://example.org/a https://example.org/b https://example.org/c"
BROKEN = "The Fran\u00c3\u00a7ais section describes a caf\u00c3\u00a9 near the station."


class NoiseTests(unittest.TestCase):
    def test_mixed_single_line_damage_preserves_both_sentences(self):
        text = f"{BEFORE} {BROKEN} {AFTER}"
        hit, = inspect_noise(text)
        self.assertEqual(text[hit.start:hit.end], BROKEN)
        result = filter_document(text, review_noise=True)
        self.assertEqual(result.text.split(), (BEFORE + " " + AFTER).split())
        self.assertEqual([d.action for d in result.decisions], ["keep", "review", "keep"])

    def test_quoted_navigation_and_markdown_table_rows_are_not_menus(self):
        for line in ('"' + MENU + '"', "'" + MENU + "'", "| " + MENU + " |"):
            self.assertFalse(inspect_noise(line))

    def test_bad_replacement_characters_do_not_hide_neighbors_or_expose_contacts(self):
        broken = "Invalid \ufffd \ufffd symbol from hello@example.org with many missing characters."
        result = filter_document(f"{BEFORE} {broken} {AFTER}", review_noise=True)
        self.assertEqual(result.text.split(), (BEFORE + " " + AFTER).split())
        review, = [d for d in result.decisions if d.action == "review"]
        self.assertIn("[EMAIL]", review.block.text)
        self.assertNotIn("hello@", review.block.text)

    def test_fenced_markdown_and_inline_html_samples_stay_out_of_review(self):
        for tag in ("code", "q", "kbd", "samp"):
            html = f"<p>Example <{tag}>{OCR}</{tag}> in the transcript.</p>"
            result = filter_document(html, input_format="html", review_noise=True)
            self.assertIn(OCR, result.text)
            self.assertFalse(any(d.action == "review" for d in result.decisions))

    def test_findings_point_to_the_original_unicode_ranges(self):
        text = f"Café records arrived.\n{PAGE}\n{AFTER}\n{TIME}"
        hits = inspect_noise(text)
        self.assertEqual([text[h.start:h.end] for h in hits], [PAGE, TIME])
        self.assertTrue(all(h.rule for h in hits))

    def test_line_noise_does_not_take_good_neighbors_with_it(self):
        for noise in (OCR, PAGE, TIME, MENU, MENU.replace("|", "»"), LINKS, BROKEN):
            with self.subTest(noise=noise):
                text = f"{BEFORE}\n{noise}\n{AFTER}"
                result = filter_document(text, review_noise=True)
                self.assertEqual(result.text.split(), (BEFORE + " " + AFTER).split())
                self.assertTrue(any(d.reasons for d in result.decisions
                                    if d.action in {"review", "partial"}))

    def test_default_filter_still_keeps_embedded_counter(self):
        self.assertIn(PAGE, filter_document(f"{BEFORE}\n{PAGE}\n{AFTER}").text)

    def test_ocr_threshold_does_not_treat_equations_or_ids_as_spelling(self):
        self.assertTrue(inspect_noise(OCR))
        for text in ("A B C D E F G", "x + y = z", "R2 D2 C3 P0 V8 X9 F4 L3",
                     "A, B, C, D, E, F, G, H"):
            self.assertFalse(inspect_noise(text), text)

    def test_encoding_damage_needs_multiple_signs(self):
        for text in (BROKEN, "A damaged \ufffd line with an unreadable \ufffd symbol."):
            self.assertTrue(inspect_noise(text), text)
        for text in ("One unreadable \ufffd symbol remains.", "One caf\u00c3\u00a9 remains."):
            self.assertFalse(inspect_noise(text), text)

    def test_standalone_markers_inside_normal_prose_are_safe(self):
        for text in (f"Refer to {PAGE} for a complete summary.",
                     f"The caption covers {TIME} in the recording.",
                     "The shipment should arrive at 12:30 on Friday."):
            self.assertFalse(inspect_noise(text), text)

    def test_link_density_is_local_to_a_line(self):
        self.assertTrue(inspect_noise(LINKS))
        self.assertFalse(inspect_noise(LINKS.replace(" ", "\n")))
        self.assertFalse(inspect_noise("https://example.org/a https://example.org/b"))
        wrapped = LINKS.replace(" ", "\n")
        self.assertEqual(filter_document(wrapped, review_noise=True).text, LINKS)

    def test_inline_menus_are_examples(self):
        for quote in ('"', "'", chr(96)):
            text = f"Example: {quote}Home | Products | Contact | Help | Sign in{quote}"
            self.assertFalse(inspect_noise(text))
            self.assertEqual(filter_document(text, review_noise=True).text, text)

    def test_page_breaks_preserve_negation_and_repeated_sentence_starts(self):
        for marker in (PAGE, TIME):
            text = f"I did not\n{marker}\napprove the use of this material."
            for mode in ("baseline", "combined", "english"):
                with self.subTest(marker=marker, mode=mode):
                    result = filter_document(text, mode=mode, review_noise=True)
                    self.assertEqual(result.text, "I did not approve the use of this material.")
                    review, = [d for d in result.decisions if d.action == "review"]
                    self.assertEqual(review.block.text, marker)
        text = ("Do not\nPage 1 of 3\npress the power button.\n\n"
                "Do not\nPage 2 of 3\npress restart.")
        self.assertEqual(filter_document(text, review_noise=True).text,
                         "Do not press the power button.\n\nDo not press restart.")

    def test_multiple_breaks_stay_within_the_original_paragraph(self):
        text = f"The board ruled that we should\n{PAGE}\nnot\n{TIME}\nclose the office."
        result = filter_document(text, review_noise=True)
        self.assertEqual(result.text, "The board ruled that we should not close the office.")
        self.assertEqual([d.block.text for d in result.decisions if d.action == "review"],
                         [PAGE, TIME])
        for boundary in ("\n", "# Heading\n", "- List item\n", "> Quoted material\n"):
            text = f"Unrelated fragment\n{PAGE}\n{boundary}{AFTER}"
            result = filter_document(text, review_noise=True)
            self.assertNotIn("Unrelated fragment", result.text)
            self.assertIn(AFTER, result.text)

    def test_abbreviations_before_a_page_break_do_not_split_off_a_qualifier(self):
        for title in ("Dr.", "J.", "Prof.", "U.S."):
            source = (f"I did not authorize {title}\n{PAGE}\nJones to make changes to the schedule.\n\n"
                      f"I did not authorize {title}\n{TIME}\nSmith to make changes to the project.")
            for mode in ("combined", "english", "baseline"):
                with self.subTest(title=title, mode=mode):
                    result = filter_document(source, review_noise=True, mode=mode)
                    self.assertEqual(result.text, source.replace(f"\n{PAGE}\n", " ").replace(f"\n{TIME}\n", " "))

    def test_adjacent_menu_and_page_label_do_not_break_a_sentence(self):
        for labels in ((PAGE, MENU), (MENU, PAGE), (TIME, OCR), (OCR, TIME), (PAGE, MENU, TIME)):
            with self.subTest(labels=labels):
                source = "\n".join(("I did not", *labels, "approve the use of this material."))
                result = filter_document(source, review_noise=True)
                self.assertEqual(result.text, "I did not approve the use of this material.")
                self.assertEqual([d.block.text for d in result.decisions if d.action == "review"],
                                 list(labels))

    def test_damaged_sentences_and_standalone_menus_do_not_join_unrelated_text(self):
        for labels in ((MENU,), (PAGE, BROKEN), (BROKEN, TIME)):
            source = "\n".join(("A stray label", *labels, AFTER))
            result = filter_document(source, review_noise=True)
            self.assertEqual(result.text, AFTER)

    def test_a_trailing_negation_before_a_menu_or_links_stays_with_its_verb(self):
        for opening in ("I did not", "Please don’t", "We cannot", "We never"):
            for labels in ((MENU,), (LINKS,), (PAGE, LINKS)):
                with self.subTest(opening=opening, labels=labels):
                    ending = "approve the use of this material."
                    source = "\n".join((opening, *labels, ending))
                    result = filter_document(source, review_noise=True)
                    self.assertEqual(result.text, f"{opening} {ending}")
                    self.assertEqual([d.block.text for d in result.decisions if d.action == "review"],
                                     list(labels))

    def test_pipe_delimited_scientific_data_are_not_a_menu(self):
        for text in ("Mass | Length | Volume | Density", "Home | 42 | 12 | 89",
                     "North » East » South » West"):
            self.assertFalse(inspect_noise(text), text)

    def test_keep_instructions_and_quantities_with_links_and_pipe_delimited_fields(self):
        for line in (f"Never open {LINKS}", f"{LINKS} Do not use", f"Limit 25 kg {LINKS}",
                     LINKS.replace(" ", " skip this ", 1), "Home | Help | 2 kg | Sample A",
                     "Home | Help | No refunds | Contact", "Home | Help | Don’t move | Contact"):
            self.assertFalse(inspect_noise(line), line)
            source = f"{BEFORE}\n{line}\n{AFTER}"
            self.assertEqual(filter_document(source, review_noise=True).text, f"{BEFORE} {line} {AFTER}")
            self.assertEqual(filter_document(line, review_noise=True), filter_document(line))
        for label in ("", "Links: ", "See also: ", "EXTERNAL LINKS ", "Sources: "):
            line = label + LINKS.replace(" ", " | ")
            hit, = inspect_noise(line)
            self.assertEqual((hit.rule, hit.start, hit.end), ("link_list", 0, len(line)))

    def test_negated_amounts_and_emphatic_verbs_survive_menu_breaks(self):
        for left, right in (("The parcel was not", "25 kg as the new label claims."),
                            ("It was not", "$50 for an extra copy."),
                            ("Do not", "OPEN the door before the next stop."),
                            ("We never", "USED that example in the study.")):
            for marker in (MENU, LINKS):
                result = filter_document(f"{left}\n{marker}\n{right}", review_noise=True)
                self.assertEqual(result.text, f"{left} {right}")
                self.assertEqual([d.block.text for d in result.decisions if d.action == "review"],
                                 [marker])

    def test_keep_signed_decimal_measurements_attached_across_adjacent_menus(self):
        for value, unit in (("-12.5", "°C"), ("+8", "%"), ("1,000", "metres"), ("24", "hours")):
            left = f"The change never exceeded {value}"
            right = f"{unit} over the entire study."
            text = "\n".join((left, MENU, LINKS, right))
            for mode in ("combined", "english", "baseline"):
                result = filter_document(text, review_noise=True, mode=mode)
                self.assertEqual(result.text, f"{left} {right}")
                self.assertEqual([d.block.text for d in result.decisions if d.action == "review"],
                                 [MENU, LINKS])

    def test_no_join_for_acronyms_years_labels_and_partial_unit_names(self):
        for left, right in (("It was not", "NASA scientists announced a new discovery."),
                            ("Please do not", "2024 was a good year for the team."),
                            ("Section 5", "minutes of the meeting were released."),
                            ("The library has 24", "meterside parking spaces near the entrance.")):
            result = filter_document(f"{left}\n{MENU}\n{right}", review_noise=True)
            self.assertEqual(result.text, right)
            self.assertEqual([d.block.text for d in result.decisions if d.action == "review"],
                             [left, MENU])

    def test_inline_samples_are_not_ocr_damage(self):
        for sample in (f"{chr(96)}{OCR}{chr(96)}", f'"{OCR}"', f"“{OCR}”"):
            text = f"The index includes {sample} as an example."
            self.assertFalse(inspect_noise(text), text)

    def test_well_formed_multilingual_prose_is_unchanged(self):
        for text in ("François a ouvert un café près de la rivière.",
                     "明天我们一起去图书馆。", "العلم نور والمعرفة قوة."):
            self.assertFalse(inspect_noise(text), text)
            self.assertEqual(filter_document(text, review_noise=True).text, text)

    def test_html_paragraphs_and_structured_examples_receive_different_treatment(self):
        source = f"<article><p>{BEFORE}</p><p>{PAGE}</p><p>{AFTER}</p></article>"
        result = filter_document(source, input_format="html", review_noise=True)
        self.assertEqual(result.text.split(), (BEFORE + " " + AFTER).split())
        for tag in ("h2", "blockquote", "pre"):
            html = f"<{tag}>{PAGE}</{tag}>"
            self.assertIn(PAGE, filter_document(html, input_format="html", review_noise=True).text)

    def test_markdown_examples_stay_in_the_output(self):
        fence = chr(96) * 3
        for text in (f"# {PAGE}", f"> {PAGE}", f"{fence}\n{PAGE}\n{fence}"):
            self.assertIn(PAGE, filter_document(text, review_noise=True).text)

    def test_pipeline_writes_only_the_suspect_text_to_review(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            source, out = root / "input.txt", root / "run"
            text = f"{BEFORE}\n{PAGE}\n{AFTER}"
            source.write_text(text, encoding="utf-8")
            run(source, out, review_noise=True)
            clean = json.loads((out / "clean.jsonl").read_bytes())
            self.assertEqual(clean["text"].split(), (BEFORE + " " + AFTER).split())
            review = json.loads((out / "review.jsonl").read_bytes())
            self.assertEqual(review["text"], PAGE)
            self.assertTrue(review["reason"])
            audit = (out / "audit.jsonl").read_text(encoding="utf-8")
            for part in (BEFORE, PAGE, AFTER):
                self.assertNotIn(part, audit)
            self.assertEqual(source.read_text(encoding="utf-8"), text)
