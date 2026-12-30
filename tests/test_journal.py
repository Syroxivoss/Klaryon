"""Scholarly layout examples invented for structural regression testing."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from klaryon import filter_document
from klaryon.pipeline import run

_LEFT = "The first team measured the width of the river after the last flood of the winter season."
_RIGHT = "A second team visited the town on Tuesday and recorded the depth at the same locations."
_DATA = ("Citation: A. Author. A short study.", "Funding: No external support.",
         "Published: 12 June.", "Copyright: The authors retain all rights.")


def box(fields=_DATA, label="article-info"):
    return f'<div class="{label}">' + "".join(f"<p>{item}</p>" for item in fields) + "</div>"


def document(extra):
    return f"<article><p>{_LEFT}</p>{extra}<p>{_RIGHT}</p></article>"


def process(page, *, enabled=True):
    return filter_document(page, input_format="html", article_body=enabled)


def marked(result, rule="article_publication"):
    return [d.block.text for d in result.decisions if rule in d.reasons]


class PublicationEvidence(unittest.TestCase):
    def test_only_identified_fields_are_reviewed(self):
        fact = "Funding changed the annual survey schedule and added a second trip in October."
        page = document(box((*_DATA, fact)))
        result = process(page)
        self.assertEqual(result.text, "\n\n".join((_LEFT, fact, _RIGHT)))
        self.assertEqual(marked(result), list(_DATA))
        for field in _DATA:
            self.assertIn(field, process(page, enabled=False).text)

    def test_turkish_labels_with_dotted_and_dotless_uppercase_i(self):
        values = ("TELİF HAKKI: Yazar.", "EDİTÖR: Yayın kurulu.", "Finansman: Yok.")
        self.assertEqual(marked(process(document(box(values, "publication_history")))), list(values))

    def test_single_label_repetition_and_adjacent_groups_do_not_supply_support(self):
        for group in (box(_DATA[:2]), box(_DATA[:1] * 4), box(_DATA[:2]) + box(_DATA[2:]),
                      box(("Editor: A.", "Funding: None.", "Publisher: Books.")),
                      box(("Citation:", "Funding: None.", "License: Terms.")),
                      box(_DATA, "article-information-elsewhere"), box(_DATA * 6)):
            with self.subTest(group=group):
                self.assertFalse(marked(process(document(group))))

    def test_anchors_must_be_independent_and_inside_the_same_article(self):
        for page in (f"<article>{box()}</article>",
                     f"<article><p>{_LEFT}</p>{box()}<p>{_LEFT}</p></article>",
                     f"<article><p>{_LEFT}</p></article><article>{box()}<p>{_RIGHT}</p></article>",
                     f"<main><p>{_LEFT}</p>{box()}<p>{_RIGHT}</p></main>",
                     f"<article><p>{_LEFT}</p>{box()}<article><p>{_RIGHT}</p></article></article>"):
            self.assertFalse(marked(process(page)))

    def test_programs_tables_quotations_and_literals_block_a_weak_inference(self):
        for extra in ("<q>Quote</q>", "<pre>value = 5</pre>",
                      "<table><tr><td>Data</td></tr></table>", "<blockquote>Note</blockquote>"):
            with self.subTest(extra=extra):
                group = box().replace("</div>", extra + "</div>")
                self.assertFalse(marked(process(document(group))))

    def test_figure_downloads_require_a_labeled_container_and_multiple_links(self):
        def controls(count, label="figure-tools"):
            links = "".join(f'<li><a href="/v{i}">View {i}</a></li>' for i in range(count))
            return f'<div class="{label}"><p>Download:</p><ul>{links}</ul></div>'
        rule = "article_figure_tools"
        self.assertEqual(marked(process(document(controls(2))), rule), ["Download:"])
        for item in (controls(1), controls(3, "figure"), "<h2>Figures</h2>",
                     '<div class="figure-carousel"><h2>Figures</h2><p>Important context.</p></div>'):
            self.assertFalse(marked(process(document(item)), rule))
        gallery = '<section class="figure-gallery"><h2>Figures</h2></section>'
        self.assertEqual(marked(process(document(gallery)), rule), ["Figures"])

    def test_actual_appendix_prose_survives_and_linked_file_headings_are_reviewed(self):
        title = "Supplementary materials"
        attachment = (
            f'<h2>{title}</h2><div class="supplementary-file">'
            '<h3><a href="/file">Appendix.</a> Further methods.</h3>'
            '<p><a href="/data">Document</a></p><p>(PDF)</p></div>'
        )
        rule = "article_attachment"
        self.assertEqual(marked(process(document(attachment)), rule),
                         [title, "Appendix. Further methods.", "(PDF)"])
        for page in (attachment.replace("(PDF)", "The readings were 48 m."),
                     attachment.replace(title, "Our interpretation"),
                     attachment.replace('href="/data"', 'class="url"'),
                     attachment.replace("supplementary-file", "other")):
            self.assertFalse(marked(process(document(page)), rule))

    def test_captioned_files_inherit_one_immediately_preceding_heading(self):
        title = "<h2>Supporting information</h2>"

        def extra(n):
            url = f"https://doi.org/10.1234/item.{n}"
            return (f'<div class="supplementary-file"><h3><a href="/item">S{n} File.</a> Field notes.</h3>'
                    f'<p>These notes cover visit {n}.</p><p><a href="{url}">{url}</a></p><p>(CSV)</p></div>')

        attachment = extra(1)
        rule = "article_attachment"
        result = process(document(title + attachment + extra(2)))
        self.assertEqual(result.text, _LEFT + "\n\n" + _RIGHT)
        self.assertEqual(marked(result, rule),
                         ["Supporting information", "S1 File. Field notes.", "These notes cover visit 1.",
                          "(CSV)", "S2 File. Field notes.", "These notes cover visit 2.", "(CSV)"])
        for group in (attachment.replace("S1 File", "Methods"), attachment.replace("10.1234", "section"),
                      attachment.replace("These notes", "<q>These notes</q>"),
                      attachment.replace("These notes", "email editor@example.org"),
                      attachment.replace("These notes", _LEFT * 8), attachment.replace("(CSV)", "(2020)"),
                      attachment.replace("supplementary-file", "appendix")):
            with self.subTest(group=group[:80]):
                self.assertFalse(marked(process(document(title + group)), rule))
        for separator in ("<h2>Results</h2>", f"<p>{_LEFT}</p>", "</article><article>"):
            page = document(title + attachment + separator + extra(2))
            self.assertNotIn("S2 File. Field notes.", marked(process(page), rule))

    def test_long_data_disclosures_need_independent_publication_fields_and_links(self):
        text = "Data availability: " + " ".join(
            f'Station {i} records from {1950 + i} to {1951 + i} cover section {i} of district {100 + i}. '
            f'<a href="/record/{i}">Archive {i} for the {1950 + i} collection.</a>'
            for i in range(18)
        )
        self.assertGreater(len(process(document(box((text,)))).decisions[1].block.text), 1400)
        field = process(document(box((*_DATA, text))))
        self.assertTrue(any(value.startswith("Data availability:") for value in marked(field)))
        for group in (box((_DATA[0], "Publisher: Sample.", "Funding: None.", text)),
                      box((_DATA[0], _DATA[2], text)),
                      box((*_DATA, text.replace("href=", "title="))),
                      box((*_DATA, text.replace("Data availability", "Funding"))),
                      box((*_DATA, text * 4))):
            result = process(document(group))
            self.assertFalse(any(len(value) > 1400 for value in marked(result)))

    def test_repetition_check_keeps_priority_in_a_publication_group(self):
        repeated = "Data availability: " + " ".join(
            f'{_LEFT} <a href="/record/{i}">Archive record for observation number {i}.</a>'
            for i in range(13)
        )
        result = process(document(box((*_DATA, repeated))))
        self.assertEqual(result.decisions[-2].reasons, ("loop",))
        self.assertEqual(marked(result), list(_DATA))

    def test_preserve_the_attribution_and_license_in_the_review_stream(self):
        with TemporaryDirectory() as folder:
            source = Path(folder) / "example.html"
            source.write_text(document(box()), encoding="utf-8")
            out = source.parent / "output"
            run(source, out, article_body=True)
            clean = json.loads((out / "clean.jsonl").read_bytes())["text"]
            self.assertEqual(clean, _LEFT + "\n\n" + _RIGHT)
            queue = [json.loads(s) for s in (out / "review.jsonl").read_bytes().splitlines()]
            self.assertEqual([x["text"] for x in queue], list(_DATA))
            self.assertTrue(all(x["reason"] == ["article_publication"] for x in queue))
            self.assertNotIn("A. Author", (out / "audit.jsonl").read_text(encoding="utf-8"))
