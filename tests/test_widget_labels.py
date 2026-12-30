"""Review a marked widget heading only when all its items were excluded."""

import gzip
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from klaryon import filter_document
from klaryon.pipeline import run
from klaryon.preview import build_preview
from klaryon.report import build_report
from klaryon.review import build_review
from klaryon.verify import verify_run


OPENING = "The station staff have assembled a collection of old equipment to show how the trains once crossed the mountain."
BEFORE = "The northern entrance first opened many years before the second building was added on the other side of the tracks."
AFTER = "Many of the engines on this line are now kept at a new workshop that the local school can visit on Fridays."
NOTE = 'Subscribe to <a href="/paper">our newsletter</a>.'
LABEL = '<h3>Related</h3>'
LINKS = (
    '<li><a href="/history">A short history of the railway</a></li>',
    '<li><a href="/track">How the first track crossed the river</a></li>',
)
DESC = "People can see the new route from the library where the community is planning a year of special exhibitions."


def unit(title=LABEL, links=LINKS, classes="sibling-links"):
    return f'<div class="{classes}">{title}<ul>{"".join(links)}</ul></div>'


def subscribe(title="Subscribe", note=NOTE, classes="callout"):
    return f'<div class="{classes}"><h3>{title}</h3><p>{note}</p></div>'


def page(box, before=BEFORE, after=AFTER, tag="article"):
    return f"<{tag}><p>{OPENING}</p><p>{before}</p>{box}<p>{after}</p></{tag}>"


def read(html, **opts):
    return filter_document(html, input_format="html", article_body=True, **opts)


def cards(count=2, caption="You may also like", heading_class="related-posts-title"):
    intro = f"<article><h1>Railway history</h1><p>{OPENING}</p><p>{BEFORE}</p></article>"
    previews = "".join(f'<article><p><a href="/visit/{i}">Visit the workshop {i}</a></p>'
                       f'<p>{DESC} The next event takes place in hall {i}.</p></article>' for i in range(count))
    return intro + f'<article><h3 class="{heading_class}">{caption}</h3>{previews}</article>'


class WidgetLabelTests(unittest.TestCase):
    def test_marked_group_with_no_retained_links(self):
        for tag in ("div", "main", "article"):
            for label in ("More stories", "İlgili haberler", "Related", "Veja também", "Diğer yazılar"):
                with self.subTest(tag=tag, title=label):
                    html = page(unit(f"<h2>{label}</h2>"), tag=tag)
                    result = read(html)
                    d = result.decisions[2]
                    self.assertEqual((d.action, d.reasons), ("review", ("related_links",)))
                    self.assertEqual(result.text.split("\n\n"), [OPENING, BEFORE, AFTER])
                    for opts in ({}, dict(mode="english")):
                        default = filter_document(html, input_format="html", **opts)
                        self.assertIn(label, default.text)
                    self.assertNotIn("/history", repr(d))

    def test_distinct_safe_destinations_and_separate_titles(self):
        original = unit()
        for markup in (
            original.replace("/track", "/history#map"), original.replace("/track", "#map"),
            original.replace("/track", "mailto:editor@example.org"), original.replace("/track", ""),
            original.replace("href=", "download href=", 1), original.replace("href=", "rel='ugc' href=", 1),
            original.replace("href=", "rel='sponsored' href=", 1),
            original.replace("href=", "onclick='go()' href=", 1),
            original.replace("<ul>", '<ul role="menu">'), original.replace("<ul>", '<ul aria-hidden="true">'),
            original.replace("<ul>", '<input type="button"><ul>'),
            original.replace("/track", "two pages"), original.replace("/track", "#"),
            original.replace("<li>", '<li aria-disabled="true">', 1),
            original.replace("<ul>", '<ul onclick="show()">'), original.replace("href=", "hidden href=", 1),
            original.replace("/track", "/" + "z" * 2049),
            original.replace("How the first track crossed the river", "A short history of the railway"),
            original.replace("Related", '<a href="/history">Related</a>'),
            original.replace("Related", '<code>Related</code>'),
            original.replace(LINKS[1], '<li><a href="/new">A map</a></li>'),
            unit(links=LINKS[:1]), unit(classes="ordinary"), unit("<h2>Historic routes</h2>"),
            unit("<p>Related</p>"), unit(f"<div>{LABEL}</div>"), original.replace("</div>", ""),
            original.replace("</ul>", "</ul><p>This list only covers our first two routes.</p>"),
        ):
            with self.subTest(box=markup[:112]):
                d = read(page(markup)).decisions[2]
                self.assertNotEqual(d.reasons, ("related_links",))

    def test_newsletter_title_needs_separate_prompt_and_body_on_both_sides(self):
        for label, prompt in (("Subscribe", NOTE), ("Newsletter", NOTE),
                              ("Abone ol", 'Bültenimize <a href="/news">abone</a> olun.')):
            for markup in (subscribe(label, prompt),
                           subscribe(label, prompt).replace("<h3>", '<div class="heading-h4">').replace("</h3>", "</div>")):
                with self.subTest(label=label):
                    result = read(page(markup))
                    self.assertEqual(result.decisions[2].reasons, ("article_promotion",))
                    self.assertEqual(result.text.split("\n\n"), [OPENING, BEFORE, AFTER])
        for html in (
            page(subscribe(note="Subscribe to our newsletter.")), page(subscribe(classes="plain")),
            page(subscribe(title="How to subscribe")), page(subscribe(), before="Short article."),
            page(subscribe(), after=""), page(subscribe(), after=BEFORE),
            page(subscribe(note="The archive describes the history of subscription services in the area.")),
            page(subscribe().replace("<h3>", "<p>").replace("</h3>", "</p>")),
            page(subscribe() + "</article><article>"), page(subscribe().replace("Subscribe", "Subscribe 4")),
        ):
            with self.subTest(html=html[-140:]):
                self.assertNotEqual(read(html).decisions[2].reasons, ("article_promotion",))

    def test_headings_for_separate_excluded_previews(self):
        for title in ("You may also like", "Você pode gostar...", "Você pode gostar…", "Benzer haberler"):
            result = read(cards(caption=title))
            self.assertEqual(result.decisions[3].reasons, ("related_links",))
            self.assertEqual(result.text.split("\n\n"), [OPENING, BEFORE])
        for html in (cards(count=1), cards(count=13), cards(caption="The proposed visit"),
                     cards(heading_class="plain"), cards().replace("<h1>", "<h2>").replace("</h1>", "</h2>")):
            with self.subTest(length=len(html)):
                self.assertNotEqual(read(html).decisions[3].reasons, ("related_links",))

    def test_disconnected_conclusions_and_policy_isolation(self):
        for n in (2, 3, 12, 13):
            links = tuple(f'<li><a href="/{i}">Museum visits in district {i}</a></li>' for i in range(n))
            html = page(unit(links=links, classes="story-links"))
            for mode in ("combined", "english"):
                result = read(html, mode=mode, review_repeats=True)
                self.assertEqual(AFTER in result.text, n <= 12)
                self.assertEqual(result.decisions[2].action, "review" if n <= 12 else "keep")
                self.assertEqual("article_link_box" in result.decisions[2].evidence, n <= 12)
                regular = filter_document(html, input_format="html", mode=mode)
                self.assertNotIn(AFTER, regular.text)
                self.assertNotIn("article_link_box", regular.decisions[2].evidence)
            for other in (
                page(unit(links=links, classes="plain")), page(unit(links=links), after=BEFORE),
                page(unit(links=links) + "</article><article>"), page(unit(links=links), before="A brief note."),
            ):
                self.assertNotIn("article_link_box", read(other).decisions[2].evidence)

    def test_preserve_real_heading_and_visible_detail(self):
        again = read(page(unit() + LABEL))
        self.assertEqual(again.text.count("Related"), 1)
        self.assertEqual(again.decisions[5].reasons, ("block_copy",))
        mixed = unit(links=(LINKS[0], '<li><a href="/visit">Meet the staff</a> at the museum on Thursday.</li>'))
        for markup in (mixed, unit().replace("<ul>", "<p>Visitors receive a copy of the plan.</p><ul>")):
            result = read(page(markup))
            self.assertEqual(result.decisions[2].action, "keep")
            self.assertIn("Related", result.text)
        self.assertEqual(read(page(unit("<h3><code>Related</code></h3>"))).decisions[2].action, "keep")

    def test_contact_link_never_supports_a_new_label_decision(self):
        html = page(unit().replace("first track", "editor@example.org"))
        for mask in (True, False):
            result = read(html, mask_contacts=mask)
            self.assertEqual(result.decisions[2].action, "keep")
            self.assertNotIn("article_link_box", result.decisions[2].evidence)
            if mask:
                self.assertNotIn("editor@", repr(result))

    def test_review_rows_preview_report_and_replay(self):
        with TemporaryDirectory() as directory:
            parent = Path(directory)
            src, dest = parent / "test.jsonl.gz", parent / "run"
            with gzip.open(src, "wt", encoding="utf8") as stream:
                for i, html in enumerate((page(unit()), page(subscribe()), cards())):
                    print(json.dumps(dict(id=f"local-private-{i}", html=html)), file=stream)
            stats = run(src, dest, article_body=True, workers=2)
            self.assertEqual(stats["reasons"]["related_links"], 2)
            self.assertEqual(stats["reasons"]["article_promotion"], 1)
            rows = list(map(json.loads, (dest / "review.jsonl").read_bytes().splitlines()))
            labels = [row["text"] for row in rows if row["reason"] in (["related_links"], ["article_promotion"])]
            self.assertEqual(labels, ["Related", "Subscribe", "You may also like"])
            self.assertTrue(verify_run(dest, source=src)["replayed"])
            queue = build_review(dest, parent / "review.html", reason="related_links", hide_text=True)
            self.assertEqual(queue["matching_rows"], 2)
            report = build_report(dest, parent / "summary.html")
            self.assertGreaterEqual(report["review_groups"]["Article layout"], 3)
            for record, expected in enumerate((3, 3, 2), 1):
                sample = build_preview(src, parent / f"sample-{record}.html", record=record,
                                       hide_text=True, article_body=True)
                self.assertEqual(sample["actions"]["keep"], expected)
            for file in parent.glob("*.html"):
                page_text = file.read_text(encoding="utf8")
                for raw in (OPENING, BEFORE, AFTER, DESC, "local-private-", "/history", "/visit/0"):
                    self.assertNotIn(raw, page_text)
            for file in dest.glob("*.json*"):
                for target in (b"/track", b"/paper", b"/visit/1"):
                    self.assertNotIn(target, file.read_bytes())
