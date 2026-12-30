"""Recover an introduction across an in-page index with paraphrased labels."""

import unittest

from klaryon import filter_document
from klaryon.quality import comparison_decisions


TITLE = "<h1>How the city maintains its bridges</h1>"
CREDIT = '<p><a href="/author">Editorial team</a></p><p>October 2, 2026</p>'
OPENING = (
    "<p>The oldest bridges in the city connect neighborhoods that were once separated by a busy port. "
    "Most residents now walk across these bridges on their way to school.</p>"
    "<p>The river has not been dredged since the last inspection in 2015. "
    "In this report we look at how the maintenance team tracks changes after a storm.</p>"
)
LABEL = "<p>Jump to a section for a quick overview:</p>"
LABELS = ("What a survey covers", "How to measure change", "Why keep old maps")
NAMES = ("Inspections", "Measurements", "Historical records")
BODIES = (
    "The engineers inspect every stone pier and write a detailed report about damage caused by floating branches.",
    "At low tide the inspectors return to measure how far the water has worn down the edges of the lower steps.",
    "Old maps provide a useful record of the channel before a second rail line was added along the north shore.",
)


def directory(n=3):
    return "<ul>" + "".join(
        f'<li><em><a href="#local-key-{i}">{LABELS[i % 3]} in district {i}</a></em></li>'
        for i in range(n)
    ) + "</ul>"


def chapters(n=3):
    return "".join(
        f'<h2 id="local-key-{i}">{NAMES[i % 3]} in area {i}</h2><p>Area {i}. {BODIES[i % 3]}</p>'
        for i in range(n)
    )


def page(index=None, body=None, *, opening=OPENING, label=LABEL, credit=CREDIT, title=TITLE):
    entries = directory() if index is None else index
    text = chapters() if body is None else body
    return title + credit + "<div>" + opening + label + entries + text + "</div>"


def read(source, **options):
    return filter_document(source, input_format="html", article_body=True, **options)


def recovered(result):
    return [d for d in result.decisions if "article_intro_outline" in d.evidence]


class LocalOutlineTests(unittest.TestCase):
    def test_link_text_can_summarize_a_local_section(self):
        for label in (LABEL, "<p>İçindekiler：</p>", "<p>Índice:</p>", "<p>Sommaire:</p>", ""):
            with self.subTest(label=label):
                source = page(label=label)
                r = read(source)
                self.assertEqual(len(recovered(r)), 2)
                self.assertTrue(r.text.startswith("The oldest bridges"))
                self.assertIn("not been dredged", r.text)
                self.assertIn("2015", r.text)
                self.assertNotIn("Jump to", r.text)
                self.assertNotIn("Editorial team", r.text)
                self.assertNotIn(LABELS[0], r.text)
                self.assertNotIn("local-key", repr(r))
                self.assertNotIn("/author", repr(r))
                self.assertTrue(all(sentence in r.text for sentence in BODIES))
                self.assertEqual(comparison_decisions(source, "html")[2], r.decisions)

    def test_sizes_and_headings(self):
        for n in (2, 3, 4, 64, 65):
            with self.subTest(n=n):
                index = directory(n).replace("ul>", "ol>")
                body = chapters(n).replace("h2", "h3")
                self.assertEqual(len(recovered(read(page(index, body, credit="")))), 2 if 3 <= n <= 64 else 0)

    def test_bad_destination_order_level_or_scope(self):
        for body in (
            chapters().replace("key-1", "key-0"),
            chapters().replace("key-0", "missing"),
            chapters().replace("key-0", "other").replace("key-1", "key-0").replace("other", "key-1"),
            chapters().replace('id="local-key-2"', 'id="local-key-2" hidden'),
            chapters().replace("h2", "h3", 2),
            chapters().replace("h2", "p", 2),
            chapters().replace("<h2", "<div><h2", 1).replace("</h2>", "</h2></div>", 1),
            chapters() + '<span id="local-key-0"></span>',
            '<p>Unconnected text before the first section.</p>' + chapters(),
            "</div><section>" + chapters() + "</section><div>",
        ):
            with self.subTest(body=body):
                self.assertFalse(recovered(read(page(body=body))))

    def test_only_one_eligible_target_per_list_item(self):
        for index in (
            directory().replace('href="#', 'href="/another#', 1),
            directory().replace("key-1", "key-0"),
            directory().replace("key-1", "key-1#"),
            directory().replace("key-1", "key- 1"),
            directory().replace("#local-key-1", "#"),
            directory().replace("<li>", "<li>Prefix ", 1),
            directory().replace("<li>", "<li hidden>", 1),
            directory().replace("<a ", '<a role="button" ', 1),
            directory().replace("<a ", "<a download ", 1),
            directory().replace("<a ", '<a rel="sponsored" ', 1),
            directory().replace("<a ", '<a onclick="return false" ', 1),
            directory().replace("</a>", '</a><a href="#extra">Extra</a>', 1),
            directory().replace("</li>", "<ul><li>Extra</li></ul></li>", 1),
            directory().replace("<ul>", '<ul role="menu">'),
            directory().replace("</ul>", ""),
        ):
            with self.subTest(index=index):
                self.assertFalse(recovered(read(page(index=index))))

    def test_require_a_closed_owner_a_title_and_an_opening_group(self):
        for source in (
            page().removesuffix("</div>"),
            page(title=""),
            page(credit=CREDIT.replace("October 2, 2026", "More stories")),
            page(credit=CREDIT.replace("Editorial team", "Join us today and read our stories")),
            page(opening=OPENING.split("</p>")[0] + "</p>"),
            page(opening=OPENING.replace("oldest", '<a href="/old">oldest</a>')),
            page(opening=OPENING.replace("oldest", "<code>oldest</code>")),
            page(opening=OPENING.replace("oldest", "team@example.org")),
            page(opening=OPENING.replace("</p><p>", "</p></div><div><p>")),
            page(label="<p>Here are the findings:</p>"),
            page(label="<p>Jump to sections</p>"),
        ):
            with self.subTest(source=source):
                self.assertFalse(recovered(read(source)))

    def test_each_destination_needs_a_different_explanation(self):
        for body in (
            chapters().replace(BODIES[1], "Short."),
            chapters().replace(BODIES[1], "Send a message to team@example.org for more details on this project."),
            chapters().replace("Area 1. " + BODIES[1], "Area 0. " + BODIES[0]),
            chapters().replace("Measurements in area 1", "Inspections in area 0"),
            chapters().replace("Area 1. ", "<code>Area 1.</code> "),
            chapters() + OPENING,
        ):
            with self.subTest(body=body):
                self.assertFalse(recovered(read(page(body=body))))

    def test_default_path_and_review_options(self):
        source = page()
        standard = filter_document(source, input_format="html")
        self.assertTrue(all(d.block.article is None for d in standard.decisions))
        result = read(source, preserve_math=True, review_repeats=True, review_noise=True)
        self.assertEqual(len(recovered(result)), 2)
        self.assertEqual(read(source).text, result.text)
