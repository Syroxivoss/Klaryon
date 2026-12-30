"""Independent labels can carry the same short answer or quantity."""

from itertools import product
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from klaryon import filter_document
from klaryon.pipeline import run


def select(body, **options):
    return filter_document(body, input_format="html", **options)


class PairedValues(unittest.TestCase):
    def test_an_answer_belongs_to_its_own_question(self):
        for opening, closing in [("", ""), ("<p>", "</p>"), ("<div>", "</div>")]:
            for a, b, v in [("Is it open?", "Is there a desk?", "Yes."),
                            ("Ücretsiz mi?", "Açık mı?", "Evet"),
                            ("営業中ですか？", "無料ですか？", "はい"),
                            ("مفتوح؟", "متاح؟", "نعم")]:
                html = "".join(f"<details><summary>{q}</summary>{opening}{v}{closing}</details>"
                               for q in (a, b))
                with self.subTest(question=a, tag=opening):
                    result = select(html)
                    self.assertEqual(result.text, "\n\n".join((a, v, b, v)))
                    self.assertEqual(result.decisions[-1].reasons, ("paired_value",))

    def test_distinct_terms_even_when_closing_tags_are_omitted(self):
        for entry in ("<dt>{}<dd>2 GB", "<dt>{}</dt><dd>2 GB</dd>",
                      "<div><dt><b>{}</b></dt><dd>2 <em>GB</em></dd></div>"):
            html = "<dl>" + entry.format("Storage") + entry.format("Memory") + "</dl>"
            with self.subTest(entry=entry):
                self.assertEqual(select(html).text, "Storage\n\n2 GB\n\nMemory\n\n2 GB")

    def test_adjacent_measures_require_a_retained_heading(self):
        for value in ("−12 °C", "%7", "3.5 mm", "1,75", "85 km/h", "24/7", "١٢ غرام"):
            html = f"<h3>First</h3><p>{value}</p><h2>Second</h2><p>{value}</p>"
            with self.subTest(value=value):
                self.assertEqual(select(html).text.split("\n\n"), ["First", value, "Second", value])
        html = "<main><h2>First</h2><p>Yes.</p><h2>Second</h2><p>Yes.</p></main>"
        self.assertEqual(select(html).text.count("Yes."), 1)

    def test_repeating_the_same_pair_does_not_reinstate_a_copy(self):
        for entry in ("<dl><dt>Weight</dt><dd>5 g</dd></dl>",
                      "<details><summary>How heavy?</summary><p>5 g</p></details>",
                      "<h3>Weight</h3><p>5 g</p>"):
            a, b = select(entry), select(entry * 2)
            self.assertEqual(a.text, b.text)
            self.assertEqual(b.decisions[-1].reasons, ("block_copy",))

    def test_no_connection_across_containers_hidden_labels_or_intervening_blocks(self):
        for middle in ("<dl><dt>Weight</dt></dl><dl><dd>2 kg</dd></dl>",
                       "<dl><dt>Weight</dt><dt hidden>Other</dt><dd>2 kg</dd></dl>",
                       "<h2>Weight</h2><section><p>2 kg</p></section>",
                       "<h2>Weight</h2><p>Previous value.</p><p>2 kg</p>",
                       "<details><summary>More information</summary>2 kg</details>",
                       "<details><summary hidden>How heavy?</summary>2 kg</details>"):
            result = select("<main><dl><dt>Load</dt><dd>2 kg</dd></dl>" + middle + "</main>")
            self.assertNotIn("Other", result.text)
            self.assertNotIn("paired_value", {x for d in result.decisions for x in d.reasons})

    def test_metadata_controls_literals_and_links_are_not_evidence(self):
        for value in ("<button>Start</button>", "<select><option>Today</option></select>",
                      '<span role="button">Apply</span>', '<a href="/">Apply</a>',
                      "See a@example.org", "<q>Apply now</q>", "<kbd>ctrl</kbd>",
                      "Sign up", "A very long explanation with many words that should stay unique."):
            html = "<dl>" + "".join(f"<dt>{label}</dt><dd>{value}</dd>"
                                    for label in ("One", "Two")) + "</dl>"
            with self.subTest(value=value):
                decision = select(html).decisions[-1]
                expected = {'<a href="/">Apply</a>': "link_collection", "Sign up": "ui_text"}
                self.assertEqual(decision.action, "drop")
                self.assertEqual(decision.reasons, (expected.get(value, "block_copy"),))
        for region in ("nav", "form", "footer", "aside", "header"):
            text = "<dl><dt>Storage<dd>2 GB<dt>Memory<dd>2 GB</dl>"
            r = select(f"<{region}>{text}</{region}>")
            self.assertFalse(any("paired_value" in d.reasons for d in r.decisions))

    def test_no_change_to_unstructured_repeats_or_sequential_control(self):
        value = "This short answer makes sense in context."
        html = f"<dl><dt>First</dt><dd>{value}</dd><dt>Second</dt><dd>{value}</dd></dl>"
        self.assertEqual(select(html, mode="baseline").text, value)
        self.assertEqual(filter_document(value + "\n\n" + value).text, value)
        self.assertEqual(select(f"<p>{value}</p>" * 2).text, value)
        self.assertEqual(select("<ul><li>More</li><li>More</li></ul>").text, "More")

    def test_other_reviews_have_priority(self):
        html = "<details><summary>Ready?</summary><p>She go home.</p></details>"
        self.assertEqual(select(html, mode="english").text, "Ready?")
        for english, repeat, noise, article in product((False, True), repeat=4):
            source = "<main><dl><dt>Storage<dd>2 GB<dt>Memory<dd>2 GB</dl></main>"
            result = select(source, mode="english" if english else "combined", review_repeats=repeat,
                            review_noise=noise, article_body=article)
            self.assertEqual(result.text.split("\n\n"), ["Storage", "2 GB", "Memory", "2 GB"])

    def test_audit_explains_recovery_without_label_or_value_text(self):
        with TemporaryDirectory() as folder:
            page = Path(folder) / "doc.html"
            page.write_text("<dl><dt>Storage<dd>2 GB<dt>Memory<dd>2 GB</dl>", encoding="utf-8")
            out = page.parent / "run"
            run(page, out)
            audit = (out / "audit.jsonl").read_text(encoding="utf-8")
            self.assertEqual(json.loads(audit)["blocks"][-1]["reason"], ["paired_value"])
            self.assertNotIn("Storage", audit)
            self.assertNotIn("2 GB", audit)
