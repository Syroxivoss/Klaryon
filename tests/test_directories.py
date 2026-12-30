"""Only include an explicitly discussed list of names, never its raw link targets."""

from dataclasses import asdict
import json
import unittest

from klaryon import filter_document
from klaryon.quality import comparison_decisions


OPENING = (
    "<h1>Community life along the old railway</h1>"
    "<p>Every year the community council draws up a report on the facilities available to families living near the stations.</p>"
    "<p>The new rail service will provide direct access to the city center from all the villages in the valley.</p>"
)
INTRO = (
    "<h3>Independent valley libraries</h3>"
    "<p>The following libraries in the valley also participated in the summer reading program this year:</p>"
)
NAMES = (
    "East Valley Libraries", "Maple Street Library", "Western Libraries", "Oak Grove Annex",
    "Riverside Reading Room", "Central Libraries", "Common Hall", "1/2 Mile Books",
)
AFTER = (
    "<h2>Services the libraries offer</h2>"
    "<p>The loan service provides books on request to dozens of remote schools throughout the district.</p>"
    "<p>Starting next year a group of volunteers will also deliver packages to readers who cannot leave their homes.</p>"
)


def listing(names=NAMES):
    return "<ul>" + "".join(f'<li><a href="/private-node/library/item-{n}/">{name}</a></li>'
                            for n, name in enumerate(names)) + "</ul>"


def read(content, **options):
    return filter_document(content, input_format="html", article_body=True, **options)


def story(items=None, *, intro=INTRO, after=AFTER, tag="article"):
    return f"<{tag}>{OPENING}{intro}{listing() if items is None else items}{after}</{tag}>"


def entries(r):
    return [d.block.text for d in r.decisions if d.reasons == ("directory_entry",)]


class DirectoryTests(unittest.TestCase):
    def test_identified_by_headings_and_two_different_paragraphs(self):
        for tag in ("article", "main"):
            raw = story(tag=tag)
            r = read(raw)
            self.assertEqual(entries(r), list(NAMES))
            self.assertEqual([d.block.article.directory_size for d in r.decisions if d.block.article.directory_size], [8])
            self.assertNotIn("private-node", json.dumps(asdict(r)))
            self.assertIn("\n\n".join(NAMES), r.text)
            self.assertEqual(entries(read(raw.replace("</li>", "", 1))), list(NAMES))
            baseline, combined, article = comparison_decisions(raw, "html")
            self.assertEqual(article, r.decisions)
            for decisions in (combined, baseline):
                self.assertFalse(any(d.reasons == ("directory_entry",) for d in decisions))

    def test_incomplete_lists_and_navigation_have_no_exception(self):
        items = listing()
        for html in (
            items.replace("</ul>", ""), items.replace("</a>", "", 1),
            items.replace("<ul>", '<ul role="menu">'), items.replace("<ul>", '<ul class="sponsored">'),
            items.replace("<li>", '<li hidden>', 1), items.replace("<li>", '<li class="related">', 1),
            items.replace("<a ", '<a rel="sponsored" ', 1), items.replace("<a ", '<a onclick="test()" ', 1),
            items.replace("<a ", '<a download ', 1), items.replace("<li>", "<li>Extra text ", 1),
            items.replace("</li>", '<a href="/more">More</a></li>', 1),
            items.replace("item-0/", "item-1"), items.replace("item-1/", "item-1/?visit=1"),
            items.replace("/private-node/", "/outside/", 1),
            items.replace("/private-node/", "https://example.org/", 1),
            items.replace("/private-node/", "//other.example/", 1),
            items.replace("/private-node/", "mailto:office@example.org", 1),
            items.replace("/private-node/", "#", 1),
            items.replace("</li>", "<ul><li>Nesting</li></ul></li>", 1),
            items.replace("Common Hall", "<code>Common Hall</code>"),
        ):
            with self.subTest(sample=html[:160]):
                self.assertFalse(entries(read(story(html))))

    def test_navigation_labels_override_similar_name_lists(self):
        for label in ("siteMap", "site-map", "popular", "menu", "nav", "links", "banners",
                      "categories", "sidebar", "related-posts", "sponsored", "footer-links"):
            with self.subTest(label=label):
                for tag in ("ul", "li"):
                    html = listing().replace(f"<{tag}>", f'<{tag} class="{label}">', 1)
                    self.assertFalse(entries(read(story(html))))

    def test_require_distinct_names_and_relevant_context(self):
        items = listing()
        for raw in (
            story(listing(NAMES[:5])),
            story(listing(tuple("Central Libraries " + str(n) for n in range(9)))),
            story(items.replace("Common Hall", "Central Libraries")),
            story(items.replace("Common Hall", "Common Hall staff@agency.example")),
            story(items.replace("Common Hall", "city.example.com")),
            story(items.replace("Common Hall", "Common Hall / Library")),
            story(items.replace("Common Hall", "Subscribe Now")),
            story(items.replace("Libraries", "Gardens")),
            story(items.replace("Common Hall", "Home")),
            story(intro=INTRO.replace(":", ".")), story(intro=INTRO.split("</h3>")[1]),
            story(intro=INTRO.replace("Independent", "Related")),
            story(after=AFTER.replace("libraries", "schools")), story(after=""),
            story(after=AFTER.replace("h2", "h4")), story(after="<p>Other news</p>"),
            story(after="</article><article>" + AFTER),
        ):
            for masking in (True, False):
                with self.subTest(raw=raw[290:420], masking=masking):
                    self.assertFalse(entries(read(raw, mask_contacts=masking)))

    def test_local_targets_are_compared_only_within_the_list(self):
        # The second list repeats every displayed name.
        raw = story(after=AFTER + INTRO + listing().replace("private-node", "other-path") + AFTER)
        r = read(raw)
        self.assertLessEqual(len(entries(r)), len(NAMES))
        self.assertLessEqual(r.text.count("Maple Street Library"), 1)

    def test_complete_trailing_section_with_one_paragraph(self):
        after = AFTER.partition("</p>")[0] + "</p>"
        for tag in ("article", "main"):
            raw = story(tag=tag, after=after)
            for mode in ("combined", "english"):
                r = read(raw, mode=mode, review_repeats=True)
                self.assertEqual(entries(r), list(NAMES))
                for d in r.decisions[-2:]:
                    self.assertIn("after_directory", d.evidence)
                    self.assertEqual(d.action, "keep")
                self.assertTrue(r.text.endswith("schools throughout the district."))
            for invalid in (
                after.replace("the district.", "the district"),
                after.replace("the district.", "the district. Contact tests@example.com."),
                after.replace("the district.", "the district. Subscribe now!"),
                after.replace("the district.", 'the <a href="/a/b">district</a>.'),
                after + "<h2>Other places</h2>",
                after.replace("libraries", "schools"),
            ):
                with self.subTest(after=invalid):
                    self.assertFalse(entries(read(story(tag=tag, after=invalid))))

    def test_size_limits_apply_to_the_entire_list(self):
        for size in (5, 6, 256, 257):
            names = tuple(f"Local Libraries {chr(65+i//26)}{chr(65+i%26)}" for i in range(size))
            result = read(story(listing(names)))
            self.assertEqual(len(entries(result)), size if 6 <= size <= 256 else 0)

    def test_turkish_name_and_topic_comparisons_keep_the_original_text(self):
        names = tuple(t.replace("Libraries", "İLÇELER") for t in NAMES)
        intro = INTRO.replace("libraries", "ilçeler")
        after = AFTER.replace("libraries", "İlçeler")
        raw = story(listing(names), intro=intro, after=after)
        self.assertEqual(entries(read(raw)), list(names))
        for duplicate in ("East Valley ilçeler", "East Valley I\u0307lçeler"):
            self.assertFalse(entries(read(raw.replace("Common Hall", duplicate))))
