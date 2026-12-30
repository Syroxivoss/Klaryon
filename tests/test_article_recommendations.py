"""Boundaries around labeled groups of short articles."""

import unittest

from klaryon import filter_document
from klaryon.quality import comparison_decisions


OPENING = (
    "A survey of the estuary found that modest changes in the height of the reeds affected "
    "the number of birds returning to nest in the spring. The team recorded every observation "
    "at four points along the northern bank.",
    "Experienced volunteers guided new members around the marsh at low tide and explained "
    "how the position of the islands had changed since the previous expedition. They took "
    "measurements at each of the marked posts.",
    "Rain did not stop the researchers from making another visit in late summer. They found "
    "more than 29 nesting sites above the former high water mark near the southern end "
    "of the old walking trail.",
)
CLOSING = (
    "An independent group will repeat the same survey after the next winter storm to "
    "determine whether the reed beds survived.",
    "The final report includes field notes and a map showing how far the islands have "
    "moved since the first survey.",
)
PANEL = (
    "<h2>Ready to get started?</h2><p>Our team will help you plan a visit to the exhibition.</p>"
    '<p><a href="/contact">Talk to our staff</a></p>'
)
INTRO = "<p>Gallery Blog</p><h2>Keep exploring this topic.</h2><p>Get more stories from our team.</p>"
TITLE = "<h1>Measuring the return of the marsh birds</h1>"


def paragraphs(items):
    return "".join(f"<p>{item}</p>" for item in items)


def cards(count=3, *, plain=False, end="...", date="March 4, 2025"):
    group = []
    for i in range(count):
        title = f'<a href="/journal/{i}">The work of volunteer group {i}</a>'
        head = (f"<div>Field notes</div><div>{title}</div><div>Editor</div><div>{date}</div>" if plain
                else f'<h3 class="entry-title">{title}</h3>')
        body = (f"Visitors from district {i} met with the museum team last week to review "
                f"the first set of photographs from the trip{end}")
        group.append(f"<article>{head}<p>{body}</p></article>")
    return "".join(group)


def page(group, *, label="<h2>Related stories</h2>", opening=OPENING, after="", inside=False):
    first = f"<article>{TITLE}{paragraphs(opening)}"
    if inside:
        return f"{first}{label}{group}{after}</article>"
    return f"{first}</article>{label}{group}{after}"


def read(source, **options):
    return filter_document(source, input_format="html", article_body=True, **options)


def marked(result):
    return [d for d in result.decisions if "story_recommendations" in d.evidence]


class SeparateStories(unittest.TestCase):
    def test_labeled_suffix_keeps_complete_article(self):
        for heading in ("Related stories", "İlgili yazılar", "También en las noticias", "À lire aussi"):
            with self.subTest(heading=heading):
                source = page(cards(), label=f"<h2>{heading}</h2>", after="<footer>Copyright</footer>")
                result = read(source)
                self.assertEqual(result.text, "\n\n".join(OPENING))
                items = marked(result)
                self.assertEqual(sum(d.block.text.startswith("Visitors") for d in items), 3)
                self.assertTrue(all(d.action == "review" and d.reasons == ("related_links",) for d in items))
                self.assertEqual(result.decisions, comparison_decisions(source, "html")[2])
                self.assertTrue(any("Visitors" in d.kept_text for d in filter_document(
                    source, input_format="html").decisions))

    def test_separate_promotion_after_the_strip(self):
        source = page(cards(4, end="…"), label=INTRO, after=PANEL)
        result = read(source)
        self.assertEqual(result.text, "\n\n".join(OPENING))
        self.assertEqual(len([d for d in marked(result) if "Visitors" in d.block.text]), 4)
        self.assertEqual(result.text, read(source, review_repeats=True).text)
        for change in (PANEL.replace("Ready to", "Where to"), PANEL.replace("plan", "plan 32"),
                       PANEL.replace("Talk to", "Work with"), PANEL.replace("plan", "avoid"),
                       PANEL.replace("plan", "write to person@example.org to plan")):
            with self.subTest(change=change):
                self.assertFalse(marked(read(page(cards(), label=INTRO, after=change))))

    def test_resume_inside_the_original_story(self):
        closing = paragraphs(CLOSING)
        for count in (3, 4, 16):
            with self.subTest(count=count):
                source = page(cards(count, end="."), label="<h2>More guides</h2>", after=closing, inside=True)
                result = read(source)
                self.assertEqual(len(marked(result)), count + 1)
                self.assertEqual(result.text, "\n\n".join(OPENING + CLOSING))
                self.assertEqual(result.decisions, comparison_decisions(source, "html")[2])

    def test_dated_link_paragraphs_need_clipped_excerpts(self):
        label = "<main><p>Also in the news</p>"
        source = page(cards(plain=True), label=label, after="</main>")
        result = read(source)
        self.assertEqual(result.text, "\n\n".join(OPENING))
        self.assertEqual(sum("Visitors" in d.block.text for d in marked(result)), 3)
        for value in ("", "Monday", "February 30, 2025"):
            with self.subTest(value=value):
                self.assertFalse(marked(read(source.replace("March 4, 2025", value))))
        self.assertFalse(marked(read(source.replace("...", "."))))

    def test_no_label_or_no_independent_story(self):
        for heading in ("", "<h2>More information</h2>", "<h2>Related topics</h2>",
                        "<h2>Other methods</h2>", '<h2><a href="/news">Related stories</a></h2>'):
            with self.subTest(heading=heading):
                self.assertFalse(marked(read(page(cards(), label=heading))))
        for body in ((), OPENING[:2], OPENING[:1] * 4):
            self.assertFalse(marked(read(page(cards(), opening=body))))
        self.assertFalse(marked(read("<h2>Related stories</h2>" + cards(8))))

    def test_story_collection_and_incomplete_resumption(self):
        for after in ("", paragraphs(CLOSING[:1]), "<article>" + paragraphs(CLOSING) + "</article>"):
            for inside in (False, True):
                with self.subTest(after=after, inside=inside):
                    self.assertFalse(marked(read(page(cards(end="."), after=after, inside=inside))))
        for count in (1, 2, 17):
            self.assertFalse(marked(read(page(cards(count)))))

    def test_mixed_or_duplicate_entries_veto_the_group(self):
        group = cards(5)
        for sub in ("<p>An extra paragraph within the story.</p>", "<blockquote>A quote.</blockquote>",
                    "<ul><li>Detailed result</li></ul>", "<pre>total = previous + 1</pre>",
                    "<table><tr><td>Independent survey</td></tr></table>"):
            with self.subTest(sub=sub):
                self.assertFalse(marked(read(page(group.replace("</article>", sub + "</article>", 1)))))
        for old, new in (("district 2", "district 0"), ("group 2", "group 0"), ("trip...", "trip."),
                         ("district 1", "district person@example.com"), ("district 4", "district DOI 4"),
                         ("district 3", 'district <a href="/link">three</a>'),
                         ("district 2", "district <code>n + 1</code>")):
            with self.subTest(new=new):
                source = page(group.replace(old, new, 1))
                self.assertFalse(marked(read(source, mask_contacts=False)))
