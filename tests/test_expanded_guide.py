"""Only explicitly open, independently supported chapters can extend a guide."""

from dataclasses import replace
import unittest

from klaryon import filter_document
from klaryon.quality import comparison_decisions, filter_blocks


def heading(level, key, title):
    return f'<h{level} id="{key}"><a href="#{key}">{title}</a></h{level}>'


def chapter(key, title, body):
    label = heading(2, key, title)
    return f"<details open><summary>{label}</summary>{body}</details>"


OPENING = (
    "<p>In late April we tested the equipment at a field station in the middle of the valley. "
    "All three sensors could record the temperature and relative humidity separately.</p>"
    "<p>The map includes the survey dates as well as the positions of every instrument used in the experiment. "
    "The nearest conventional weather station is more than thirty kilometres away.</p>"
    "<p>We could track the movement of water along the ridge using changes in the measurements "
    "collected from one week to the next during the summer months.</p>"
)
TASKS = (
    "<ul><li>Compare the gauge with the records from last summer.</li>"
    "<li>Keep at least two independent value columns on each sheet.</li>"
    "<li>Do not replace a missing reading with a zero.</li></ul>"
)
STEPS = "".join(
    heading(3, f"point-{n}", f"Observation point {n}") + f"<p>Read column {n}.</p>"
    for n in range(1, 9)
)
CHECK = (
    "<p>To confirm the new settings, click the blue indicator and make sure that both "
    "temperature curves remain visible on the chart.</p>"
)
LAST = (
    "<p>After the third day we found that the gauge on the southern slope had not moved "
    "more than 12 millimetres from its original position.</p>"
)
A = chapter("survey", "Initial observations", OPENING)
B = chapter("list", "Data quality checks", TASKS)
C = chapter("protocol", "Field procedure", STEPS + CHECK)
D = chapter("results", "Findings", LAST)
GUIDE = A + B + C + D


def read(markup, outer="div", **options):
    return filter_document(f"<{outer}>{markup}</{outer}>", input_format="html", article_body=True, **options)


def recovered(result):
    return [d for d in result.decisions if set(d.evidence) & {"expanded_heading", "expanded_guide"}]


class ExpandedGuideTests(unittest.TestCase):
    def test_local_chapter_links_restore_local_headings_bullets_and_the_last_paragraph(self):
        for outer in ("body", "div", "section", "main", "article"):
            with self.subTest(outer=outer):
                result = read(GUIDE, outer)
                self.assertEqual(len(result.decisions), 28)
                self.assertTrue(all(d.action == "keep" for d in result.decisions))
                self.assertEqual(result.decisions[0].block.article.expanded_sections, (4, 8, 26, 28))
                self.assertEqual(sum(d.reasons == ("chapter_heading",) for d in recovered(result)), 12)
                self.assertIn("Do not replace a missing reading with a zero.", result.text)
                self.assertIn("expanded_guide", result.decisions[-1].evidence)
                self.assertIn("had not moved more than 12 millimetres", result.text)

    def test_article_selection_is_opt_in_and_matches_the_shared_reader(self):
        source = f"<div>{GUIDE}</div>"
        reference = read(GUIDE)
        baseline, general, selected = comparison_decisions(source, "html")
        self.assertEqual(selected, reference.decisions)
        for mode, decisions in (("baseline", baseline), ("combined", general)):
            plain = filter_document(source, input_format="html", mode=mode)
            self.assertEqual(plain.decisions, decisions)
            self.assertFalse(recovered(plain))
            self.assertEqual("12 millimetres" in plain.text, mode == "baseline")
        self.assertEqual(read(GUIDE, preserve_math=True).text, reference.text)

    def test_local_heading_markup_never_emits_ids_handlers_or_hidden_icons(self):
        link = '<a href="#survey">'
        icon = '<a aria-hidden="true" href="#survey">Invisible icon</a>'
        markup = GUIDE.replace(link, '<a href="#survey" onclick="unused-handler">').replace(
            "</h2>", icon + "</h2>", 1
        ).replace('survey"', 'local-anchor-only"')
        result = read(markup)
        self.assertTrue(recovered(result))
        self.assertIn("Initial observations", result.text)
        for value in ("Invisible icon", "unused-handler", "local-anchor-only"):
            self.assertNotIn(value, repr(result))

    def test_closed_nested_mixed_and_unfinished_chapters_do_not_count(self):
        for altered in (C.replace(" open", ""), C.replace(" open", " hidden open"),
                        C.replace(" open", ' open role="menu"'), C.replace(" open", " open inert"),
                        C.replace("<summary>", "<summary hidden>"), C.replace("summary", "div"),
                        C.replace("</summary>", ""), C.replace("</details>", ""),
                        C.replace(CHECK, "<details open>" + CHECK + "</details>")):
            with self.subTest(case=altered[:120]):
                self.assertFalse(recovered(read(A + B + altered + D)))

    def test_links_must_be_single_local_and_distinct(self):
        link = '<a href="#point-2">'
        for altered in ('<a href="/other#point-2">', '<a href="#point-1">', '<a href="#">',
                        '<a href="#point-2" role="button">', '<a tabindex="0" href="#point-2">',
                        '<a href="#point-2">First</a>' + link, 'Partial ' + link):
            with self.subTest(case=altered):
                self.assertFalse(recovered(read(GUIDE.replace(link, altered))))
        self.assertFalse(recovered(read(GUIDE.replace("point-2", "point-1"))))

    def test_matching_adjacency_is_required_for_the_group(self):
        for markup in (A + B + "<p>Outside the guide.</p>" + C + D,
                       "<div>" + A + B + "</div><div>" + C + D + "</div>",
                       A + B + "<div></div>" + C + D, A + B + "<hr>" + C + D):
            self.assertFalse(recovered(read(markup)))

    def test_menus_form_controls_and_related_panels_cannot_supply_support(self):
        for outer in ("aside", "nav", "footer", "header", "form"):
            self.assertFalse(recovered(read("<div>" + GUIDE + "</div>", outer)))
        for item in ('<button>Continue</button>', '<input value="ignored">', '<aside>More</aside>',
                     '<nav>Browse</nav>', '<div role="toolbar">More</div>'):
            self.assertFalse(recovered(read(GUIDE.replace(CHECK, item + CHECK))))

    def test_distinct_text_in_three_sections_is_required(self):
        self.assertFalse(recovered(read(A + B + C)))
        self.assertFalse(recovered(read(GUIDE.replace("Findings", "Initial observations"))))
        self.assertFalse(recovered(read(GUIDE.replace(OPENING, LAST).replace(CHECK, LAST))))
        menu = '<ul><li><a href="/next">Read the next story published this morning</a></li></ul>'
        self.assertFalse(recovered(read(GUIDE.replace(CHECK, menu))))

    def test_prompts_and_unsupported_neighbours_stay_out(self):
        prompt = "<p>Click here to buy now and subscribe to our newsletter.</p>"
        links = '<ul><li><a href="/other">A related story with a separate publication date</a></li></ul>'
        next_page = chapter("more", "More reading", links)
        result = read(GUIDE.replace(CHECK, prompt + CHECK) + next_page + "<p>Unrelated announcement.</p>")
        self.assertIn("both temperature curves", result.text)
        for text in ("Click here", "More reading", "A related story", "Unrelated announcement"):
            self.assertNotIn(text, result.text)

    def test_code_and_inline_expressions_keep_their_separate_decisions(self):
        code = "<pre>if reading &lt; 0:\n    return 0</pre>"
        inline = "<li>Check whether <code>quantity &gt; 10</code> still holds.</li>"
        result = read(GUIDE.replace(CHECK, code + CHECK).replace("</ul>", inline + "</ul>"))
        block = next(d for d in result.decisions if d.block.kind == "code")
        self.assertEqual(block.reasons, ("code_block",))
        self.assertIn("quantity > 10", result.text)
        self.assertIn("return 0", result.text)
        self.assertIn("12 millimetres", result.text)

    def test_unsafe_chapter_cannot_supply_the_last_anchor(self):
        for unsafe in ("team@example.org", "https://example.org", "Subscribe to our newsletter"):
            markup = GUIDE.replace("the third day", unsafe)
            self.assertFalse(recovered(read(markup, mask_contacts=False)))

    def test_a_second_link_inside_inline_formatting_invalidates_the_heading(self):
        for target in ("/other", "#survey"):
            link = f'<span><a href="{target}">Elsewhere</a></span>'
            self.assertFalse(recovered(read(GUIDE.replace("</h2>", link + "</h2>", 1))))

    def test_instructions_and_factual_mentions_are_distinct_from_appeals(self):
        facts = (
            "<p>We did not buy the replacement panel.</p>"
            "<p>For this model, a subscription was not required after 2021.</p>"
        )
        appeals = "<p>Download our new brochure.</p><p>Contact our support team today.</p>"
        result = read(GUIDE.replace(CHECK, facts + appeals + CHECK))
        self.assertIn("not buy the replacement", result.text)
        self.assertIn("not required after 2021", result.text)
        self.assertNotIn("Download our", result.text)
        self.assertNotIn("Contact our", result.text)

    def test_stale_end_positions_are_not_followed(self):
        blocks = [d.block for d in read(GUIDE).decisions]
        self.assertFalse(recovered(filter_blocks(blocks[:-1], web=True)))
        for bounds in ((0, 8, 26, 28), (4, 3, 26, 28), (4, 8, 26, 9000)):
            first = replace(blocks[0], article=replace(blocks[0].article, expanded_sections=bounds))
            self.assertFalse(recovered(filter_blocks([first, *blocks[1:]], web=True)))
