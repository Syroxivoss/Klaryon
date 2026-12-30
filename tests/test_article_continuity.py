"""An article can surround a strip of headlines or follow a separate summary."""

import unittest

from klaryon import filter_document
from klaryon.quality import comparison_decisions


OPENING = (
    "<p>Residents of the eastern valley supported the restoration of the railway because it provides regular access to the regional hospital.</p>"
    "<p>The engineers have inspected the railway crossing and the historic timber bridge to prepare the construction schedule for the summer.</p>"
)
END = (
    "<p>According to the county planners, the first train will arrive on the western bank in early September and will carry students to the new school.</p>"
)
LABEL = "<header><h2>Editor’s picks</h2></header>"
TITLES = (
    "How seasons change the local landscape",
    "The long history of an abandoned canal",
    "Another station reopens in the mountains",
)
LINKS = "".join(f'<h3><a href="/news/{i}">{t}</a></h3>' for i, t in enumerate(TITLES))
POINTS = (
    "Valley residents explain why local access to the hospital matters.",
    "The railway engineers will publish a new timetable this summer.",
    "The historic bridge is part of the restoration schedule.",
)


def article(gap=LABEL + LINKS, end=END, lead=OPENING):
    return f"<main><div>{lead}{gap}{end}</div></main>"


def summary(points=POINTS, body=OPENING, label="Key points", *, outside=True):
    title = f"<h2>{label}</h2>"
    entries = "".join(f"<li>{text}</li>" for text in points)
    box = f'<div class="story-highlights">{"" if outside else title}<ul>{entries}</ul></div>'
    return f'<main>{title if outside else ""}{box}<article>{body}{END}</article></main>'


def read(raw, **opts):
    return filter_document(raw, input_format="html", article_body=True, **opts)


def find(result, flag):
    return [d for d in result.decisions if flag in d.evidence]


class LinkedHeadlines(unittest.TestCase):
    def test_resume_the_paragraph_after_a_recommendation_strip(self):
        first, rest = LINKS.split("</h3>", 1)
        for gap in (LABEL + LINKS, first + "</h3>" + LABEL + rest):
            raw = article(gap)
            r = read(raw)
            self.assertEqual(r.text, read(article("")).text)
            d, = find(r, "article_across_headlines")
            self.assertEqual(d.block.text, d.kept_text)
            self.assertNotIn("picks", r.text)
            self.assertNotIn("mountains", r.text)
            self.assertEqual(comparison_decisions(raw, "html")[2], r.decisions)

    def test_explicit_header_stays_in_review(self):
        raw = article().replace("main>", "article>")
        r = read(raw)
        d, = find(r, "article_across_headlines")
        self.assertIn("September", d.kept_text)
        self.assertEqual(r.decisions[2].reasons, ("article_header",))
        self.assertNotIn("picks", r.text)

    def test_high_link_density_is_not_sufficient(self):
        for raw in (
            article(LINKS), article(LABEL + LABEL + LINKS),
            article(LABEL.replace("Editor’s picks", "Chapter three") + LINKS),
            article(LABEL + LINKS.replace(TITLES[1], TITLES[0])),
            article(LABEL + LINKS.replace("h3", "p")),
            article(LABEL + LINKS, end=f"<div>{END}</div>"),
            article(LABEL + LINKS, end="</div></main><main><div>" + END),
            article(LABEL + LINKS, end=END.replace("planners", "team@example.org")),
            article(LABEL + LINKS, end=END.replace("planners", "<code>count()</code>")),
            article(LABEL + LINKS, lead=OPENING.split("</p>", 1)[1]),
        ):
            with self.subTest(raw=raw):
                self.assertFalse(find(read(raw, mask_contacts=False), "article_across_headlines"))


class OpeningHighlights(unittest.TestCase):
    def test_restore_an_independent_list_before_the_story(self):
        for outside in (True, False):
            raw = summary(outside=outside)
            r = read(raw)
            ds = find(r, "opening_highlights")
            self.assertEqual([d.kept_text for d in ds], ["Key points", *POINTS])
            self.assertTrue(r.text.endswith(read(article("")).text))
            before, default, body = comparison_decisions(raw, "html")
            self.assertEqual(r.decisions, body)
            for other in (before, default):
                self.assertFalse(any("opening_highlights" in d.evidence for d in other))

    def test_summary_requires_context_and_independent_content(self):
        for raw in (
            summary(points=POINTS[:1]),
            summary(points=POINTS + (POINTS[1],)),
            summary(points=POINTS[1:] + ("A popular sculpture exhibition opens tomorrow in the town hall.",)),
            summary(label="More stories"),
            summary(body=OPENING.replace("railway", "team@example.org")),
            summary(body=OPENING.replace("</p><p>", "</p><div><p>") + "</div>"),
            summary(body=OPENING + f"<p>{POINTS[1]}</p>"),
            summary().replace("story-highlights", "news"),
            summary().replace("Valley residents", '<a href="/other">Valley residents</a>'),
            summary().replace("</ul>", "</ul><button>More</button>"),
        ):
            with self.subTest(raw=raw):
                self.assertFalse(find(read(raw, mask_contacts=False), "opening_highlights"))
