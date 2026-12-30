"""Synthetic examples for the journal article reader."""

import unittest

from klaryon import filter_document


_MML = 'xmlns:m="http://www.w3.org/1998/Math/MathML"'
_HEADING = "Stations and distances"
_LEFT = "The town placed a new marker near each entrance along the footpath."
_RIGHT = "The second survey used the same route through the northern part of the valley."
_MATH = "<m:math><m:mfrac><m:mn>5</m:mn><m:mn>8</m:mn></m:mfrac></m:math>"


def document(body, front="", tail=""):
    return (f"<article {_MML}><front><article-meta>{front}</article-meta></front>"
            f"<body>{body}</body>{tail}</article>")


def parse(body, front="", tail="", **options):
    return filter_document(document(body, front, tail), input_format="jats", **options)


def review(result, reason):
    return [d.block.text for d in result.decisions if d.action == "review" and reason in d.reasons]


class JournalArticles(unittest.TestCase):
    def test_keep_primary_abstract_and_reading_order_with_only_one_article(self):
        front = ("<title-group><article-title>The path survey</article-title></title-group>"
                 "<contrib-group><contrib><email>PRIVATE</email></contrib></contrib-group>"
                 "<permissions><copyright-statement>Attribution</copyright-statement>"
                 "<license><license-p>Example license.</license-p></license></permissions>"
                 "<abstract abstract-type='graphical'><p>Short guide.</p></abstract>"
                 "<abstract><p>Opening <italic>summary</italic>.</p></abstract>"
                 "<abstract><p>Additional summary.</p></abstract>")
        content = f"<sec><label>1</label><title>{_HEADING}</title><p>{_LEFT}</p><sec><p>{_RIGHT}</p></sec></sec>"
        other = ("<sub-article><body><p>PRIVATE</p></body></sub-article>"
                 "<response><body><p>PRIVATE</p></body></response>")
        result = parse(content, front, other)
        self.assertEqual(result.text, "\n\n".join(("Opening summary.", "1 " + _HEADING, _LEFT, _RIGHT)))
        self.assertNotIn("PRIVATE", repr(result))
        self.assertEqual(review(result, "article_title"), ["The path survey"])
        self.assertEqual(review(result, "article_publication"), ["Attribution", "Example license."])
        self.assertEqual(review(result, "journal_note"), ["Short guide.", "Additional summary."])
        self.assertEqual((result.jats.abstracts, result.jats.sections, result.jats.sub_articles), (1, 2, 2))

    def test_unwrapped_abstract_and_caption_are_not_lost(self):
        content = f"<fig><caption>Unwrapped legend.</caption></fig><p>{_RIGHT}</p>"
        r = parse(content, "<abstract>A <italic>brief</italic> overview.</abstract>")
        self.assertEqual(r.text, "A brief overview.\n\n" + _RIGHT)
        self.assertEqual(review(r, "article_caption"), ["Unwrapped legend."])

    def test_structural_titles_and_list_positions_survive_ordinary_block_deduplication(self):
        front = "<abstract><sec><title>Results</title><p>First result.</p></sec></abstract>"
        body = (f"<sec><title>Results</title><p>{_RIGHT}</p><list><list-item><p>None</p></list-item>"
                f"<list-item><p>None</p></list-item></list><p>{_RIGHT}</p></sec>")
        result = parse(body, front)
        self.assertEqual(result.text.split("\n\n"), ["Results", "First result.", "Results", _RIGHT, "None", "None"])
        self.assertEqual(sum("journal_context" in d.evidence for d in result.decisions), 2)
        self.assertEqual(result.decisions[-1].reasons, ("block_copy",))

    def test_section_list_tails_quotes_and_code_keep_structure(self):
        content = ("<sec><p>Paths include<list><list-item><label>A.</label><p>Old road</p></list-item>"
                   "<list-item><p>New road</p><list><list-item><p>Side route</p></list-item></list>"
                   "</list-item></list>and a river crossing.</p>"
                   "<disp-quote><p>Walk back to the bridge.</p></disp-quote>"
                   "<preformat>width = 3\n    height = 5</preformat></sec>")
        result = parse(content)
        self.assertEqual(result.text.split("\n\n"),
                         ["Paths include", "A. Old road", "New road", "Side route", "and a river crossing.",
                          "Walk back to the bridge.", "width = 3\n    height = 5"])
        self.assertEqual([d.block.kind for d in result.decisions],
                         ["paragraph", "list", "list", "list", "paragraph", "quote", "code"])

    def test_inline_note_and_figure_cannot_break_a_sentence(self):
        content = ("<p>The town<fn><label>1.</label><p>Later note.</p></fn> recorded "
                   '<fig><graphic href="PRIVATE"/><caption><p>A map.</p></caption></fig>'
                   'the <ext-link href="PRIVATE">first distance</ext-link> on Saturday.</p>')
        result = parse(content)
        self.assertEqual(result.text, "The town recorded the first distance on Saturday.")
        self.assertEqual(review(result, "journal_note"), ["1. Later note."])
        self.assertEqual(review(result, "article_caption"), ["A map."])
        self.assertEqual(result.jats.figures, 1)
        self.assertNotIn("PRIVATE", repr(result))

    def test_table_alternatives_nested_rows_and_notes_have_one_copy(self):
        content = (f'<p>{_LEFT}</p><table-wrap><caption><title>Field data</title></caption>'
                   '<alternatives><graphic href="PRIVATE"/><table>'
                   '<thead><tr><th>Place</th><th>Width</th></tr></thead>'
                   '<tbody><tr><td><p>North</p><p>Bank</p></td><td>8</td></tr>'
                   '<tr><td>Total<table><tr><td>Inner</td></tr></table></td><td>16</td></tr>'
                   '</tbody></table></alternatives><table-wrap-foot><fn><p>Feet.</p></fn></table-wrap-foot>'
                   f'</table-wrap><p>{_RIGHT}</p>')
        result = parse(content)
        self.assertEqual(result.text, _LEFT + "\n\n" + _RIGHT)
        self.assertEqual(review(result, "journal_table"), ["Place | Width", "North Bank | 8", "Total | 16", "Inner"])
        self.assertEqual(review(result, "journal_note"), ["Feet."])
        self.assertEqual(result.jats.tables, 2)
        self.assertNotIn("PRIVATE", repr(result))

    def test_back_matter_with_repeated_content_does_not_enter_clean_text(self):
        tail = ("<back><ack><p>We thank the volunteers.</p></ack><ref-list><title>Sources</title>"
                "<ref><label>1.</label><citation-alternatives><mixed-citation>River maps, 1900.</mixed-citation>"
                "<element-citation>PRIVATE</element-citation></citation-alternatives></ref></ref-list>"
                f"<app-group><app><p>{_RIGHT}</p></app></app-group></back>")
        result = parse(f"<p>{_LEFT}</p>", tail=tail)
        self.assertEqual(result.text, _LEFT)
        self.assertEqual(review(result, "article_references"), ["Sources", "1. River maps, 1900."])
        self.assertEqual(review(result, "article_credits"), ["We thank the volunteers."])
        self.assertEqual(review(result, "article_attachment"), [_RIGHT])
        self.assertEqual(result.jats.references, 1)
        self.assertNotIn("PRIVATE", repr(result))

    def test_supplements_notes_and_unknown_containers_remain_reviewable(self):
        content = (f'<p>{_LEFT}</p><sec sec-type="supplementary-material"><title>Files</title>'
                   '<supplementary-material><label>1</label><caption><p>Map</p></caption>'
                   '</supplementary-material></sec><extension>Local notes</extension>')
        for mode in ("combined", "english", "baseline"):
            result = parse(content, mode=mode)
            self.assertEqual(result.text, _LEFT)
            self.assertEqual(review(result, "article_attachment"), ["Files", "1", "Map"])
            self.assertEqual(review(result, "journal_note"), ["Local notes"])
            self.assertEqual(result.jats.supplements, 1)


class JournalNotation(unittest.TestCase):
    def test_use_presentation_math_once_in_each_location_with_or_without_html_flags(self):
        formula = f'<alternatives><graphic href="PRIVATE"/><tex-math>PRIVATE</tex-math>{_MATH}</alternatives>'
        markup = (f"<p>We sampled <inline-formula>{formula}</inline-formula> of each district.</p>"
                  f"<disp-formula>{formula}<label>(1)</label></disp-formula>")
        r = parse(markup)
        self.assertEqual(r.text, "We sampled (5)/(8) of each district.\n\n(5)/(8) (1)")
        self.assertNotIn("PRIVATE", repr(r))
        self.assertEqual((r.jats.formulas, r.jats.unresolved, r.standalone_math_images), (2, 0, 0))
        self.assertEqual(r, parse(markup, preserve_math=True, article_body=True))
        self.assertEqual(r.decisions[-1].reasons, ("math_expression",))

    def test_masking_and_explicit_scripts_protect_the_correct_spans(self):
        content = ("<p>Ask info@example.org about <italic>X</italic><sub>n</sub><sup>2</sup> "
                   "and <monospace>We was late.</monospace> We was tired.</p>")
        r = parse(content, mode="english")
        d, = r.decisions
        self.assertEqual(d.action, "partial")
        self.assertEqual(d.masks, 1)
        self.assertEqual(d.kept_text, "Ask [EMAIL] about X_(n)^(2) and We was late.")
        self.assertEqual([d.block.text[a:b] for a, b in d.block.literal_spans],
                         ["_(n)", "^(2)", "We was late."])

    def test_spacing_token_is_not_a_missing_operand(self):
        units = "<m:mi>x</m:mi><m:mo>&#160;</m:mo><m:mo>+</m:mo><m:mn>1</m:mn>"
        self.assertEqual(parse(f"<disp-formula><m:math>{units}</m:math></disp-formula>").text, "x + 1")
        for bad in ("<m:mo/>", "<m:mfrac><m:mn>1</m:mn><m:mo>&#160;</m:mo></m:mfrac>"):
            r = parse(f"<p>Check <inline-formula><m:math>{bad}</m:math></inline-formula> here.</p>")
            self.assertEqual(r.jats.unresolved, 1)
            self.assertEqual(r.text, "")
            self.assertEqual(len(review(r, "unresolved_math")), 1)

    def test_missing_or_ambiguous_math_does_not_create_clean_values(self):
        for bad in ('<tex-math>PRIVATE</tex-math>', '<graphic href="PRIVATE"/>', _MATH * 2,
                    '<m:math><m:unknown>7</m:unknown></m:math>'):
            page = f"<p>We expected <inline-formula>{bad}</inline-formula> units.</p>"
            r = parse(page)
            self.assertEqual((r.jats.formulas, r.jats.unresolved), (1, 1))
            self.assertEqual(r.text, "")
            self.assertEqual(len(review(r, "unresolved_math")), 1)
            self.assertNotIn("PRIVATE", repr(r))
        r = parse('<disp-formula><graphic href="PRIVATE"/></disp-formula>')
        self.assertEqual(r.standalone_math_images, 1)
        self.assertEqual(r.decisions, ())
