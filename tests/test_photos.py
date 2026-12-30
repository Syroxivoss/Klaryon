"""Limit caption recovery to corroborated images and visible role evidence."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from klaryon import filter_document
from klaryon.pipeline import run
from klaryon.quality import comparison_decisions
from klaryon.verify import verify_run


TEXT = (
    "Our volunteers compared the three maps of Route 16A with the version used for local planning last year.",
    "They noticed that the shaded area on Route 16A covered the entire neighborhood near the train station.",
    "Council members visited the area on a Saturday morning to check the new markings against the survey.",
    "The final plan kept the old route and added two stops within easy reach of the community center.",
)
TITLES = ("Southern end of Route 16A", "A map of Route 16A", "Route 16A")


def photo(alt, text=None, *, group="article-image", note="small"):
    label = text if text is not None else alt
    return (f'<div><div class="{group}"><img alt="{alt}" src="/one"></div>'
            f'<span class="{note}">{label}</span></div>')


def source(items, body=TEXT):
    return "<article>" + "".join(f"<p>{line}</p>" for line in body[:2]) + "".join(items) + "".join(
        f"<p>{line}</p>" for line in body[2:]
    ) + "</article>"


def read(html, **kwargs):
    return filter_document(html, input_format="html", article_body=True, **kwargs)


def labels(result):
    return [d.block.text for d in result.decisions if d.action == "review" and d.reasons == ("article_caption",)]


class PhotoSeriesTests(unittest.TestCase):
    def test_repeated_image_layout_and_independent_numbers(self):
        raw = source(map(photo, TITLES))
        result = read(raw)
        self.assertEqual(labels(result), list(TITLES))
        self.assertEqual(result.text, "\n\n".join(TEXT))
        self.assertEqual(result.decisions, comparison_decisions(raw, "html")[2])
        self.assertIn("Southern end of Route 16A", filter_document(raw, input_format="html").text)
        for subset in (TITLES[:2], TITLES[:1] * 5, TITLES[:2] * 3):
            self.assertFalse(labels(read(source(map(photo, subset)))))

    def test_label_extension_requires_an_exact_sibling_and_no_extra_claim(self):
        alt = "Updated transit map"
        longer = alt + " for the new Route 16A"
        extras = [photo(alt, longer), photo(alt, alt + " for Route 17B"),
                  photo(alt, alt + " shows Route 16A was not used")]
        raw = source([*map(photo, TITLES), *extras])
        self.assertEqual(labels(read(raw)), [*TITLES, longer])

    def test_unknown_or_changed_measures_are_preserved(self):
        values = ("Route 16", "Route 16B", "Route 16A is not closed", "No change to Route 16A",
                  "Route 16A is open.", "Route 16A açık değil", "Revenue rose 16%", "At -16 degrees",
                  "Distance: 16 km", "Route 16A!", "Route 16A costs $8", "Route 16A at 16:00")
        result = read(source(map(photo, TITLES + values)))
        self.assertEqual(labels(result), list(TITLES))
        for value in values:
            self.assertNotIn(value, labels(result))

    def test_single_owner_and_complete_wrappers(self):
        cards = [photo(t) for t in TITLES]
        for html in (
            source(cards, TEXT[:2]), source(cards, tuple(t.replace("16A", "16B") for t in TEXT)),
            source(f"<section>{item}</section>" for item in cards),
            source(item.replace("article-image", "report") for item in cards),
            source(item.replace("small", "ordinary") for item in cards),
            source(item.replace("<img", "<img hidden") for item in cards),
            source(item.replace("<img", '<img role="presentation"') for item in cards),
            source(item.replace("<img", '<img alt="Another figure"><img') for item in cards),
            source(item.replace("<span", "Introductory text <span") for item in cards),
            source(item.replace('<span class="small">', '<span class="small"><code>')
                   .replace("</span>", "</code></span>") for item in cards),
            source(item.replace('<span class="small">', '<span class="small"><a href="/a">')
                   .replace("</span>", "</a></span>") for item in cards),
        ):
            with self.subTest(html=html[:160]):
                self.assertFalse(labels(read(html)))

    def test_many_labels_cannot_isolate_a_conclusion(self):
        names = ("Lane", "Hill", "Park", "Dock", "Court", "Market", "School", "Bridge", "Valley", "Station")
        pictures = [photo(f"{place} on Route 16A") for place in names]
        html = source(pictures).replace("article>", "body>")
        result = read(html)
        self.assertEqual(labels(result), [f"{place} on Route 16A" for place in names])
        self.assertEqual(result.text, "\n\n".join(TEXT))
        self.assertEqual(result.decisions, comparison_decisions(html, "html")[2])

    def test_privacy_and_visible_text_in_a_replay(self):
        hidden = "Value-only label 991"
        box = photo(hidden, "Visible text describing a different route")
        raw = source([*map(photo, TITLES), box, photo("Email contact@example.org for Route 16A")])
        result = read(raw)
        self.assertNotIn(hidden, repr(result))
        self.assertNotIn("contact@example.org", repr(result))
        self.assertEqual(labels(result), list(TITLES))
        with TemporaryDirectory() as directory:
            path = Path(directory)
            src = path / "story.html"
            src.write_text(raw, encoding="utf-8")
            output = path / "result"
            run(src, output, article_body=True)
            self.assertTrue(verify_run(output, source=src)["replayed"])
            for file in output.iterdir():
                self.assertNotIn(hidden.encode(), file.read_bytes())
                self.assertNotIn(b"contact@example.org", file.read_bytes())

    def test_labeled_credit_requires_the_same_captioned_figure(self):
        caption = "<figcaption>Archive map</figcaption>"
        by = '<div class="photo-credit">(Town Archives)</div>'
        raw = source(["<figure>" + caption + by + "</figure>"])
        self.assertEqual(labels(read(raw)), ["Archive map", "(Town Archives)"])
        for example in (
            caption + by.replace("photo-credit", "notice"), caption + by.replace("Archives", "Archives 1916"),
            caption + "</figure><figure>" + by, by, caption + by.replace("Archives", "<code>Archives</code>"),
            caption + by.replace("(Town Archives)", "The archives hold additional copies."),
        ):
            expected = ["Archive map"] if caption in example else []
            self.assertEqual(labels(read(source(["<figure>" + example + "</figure>"]))), expected)
