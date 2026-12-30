"""Separate story promotions without losing citations or surrounding paragraphs."""

import unittest

from klaryon import filter_document
from klaryon.quality import comparison_decisions


START = (
    "<p>Residents walked along the coast before daybreak to measure how far the water had moved overnight.</p>"
)
BETWEEN = "<p>Rain continued into the early morning as the last boats arrived at the northern jetty.</p>"
FURTHER = "<p>The volunteers made new maps of each landing and recorded where the birds had moved.</p>"
END = "<p>By evening the estimates were ready and the team had finished a second round of interviews.</p>"
THEME = (
    "The town library will exhibit records from the {n} season. "
    "Find <a href='/events/{n}'>the full schedule</a>."
)
TAIL = (
    "<p>Our expanded travel guide covers every landing along the coast and includes maps of all the main routes. "
    '<a href="/trial">Click here to start your trial now!</a></p>'
    "<p>Get the latest news from Shoreline!</p>"
    '<ul><li><a href="/one">Northern station</a></li><li><a href="/two">Western station</a></li></ul>'
)
TOPICS = "".join(f'<li><a href="/guide/{i}">A guide to the western coast {i}</a></li>' for i in range(5))
PUBLICATION = (
    '<p>Explore further</p><p><a href="/topic">The birds of the western coast</a></p>'
    "<p>More information: Long-term observations of seabird colonies near the coast and the role of weather. "
    "Marine Research. DOI 10.1234/example.123</p>"
)
CARDS = "".join(
    f'<h3><a href="/place/{i}">Notes from the coastal region {i}</a></h3>'
    f'<p>Read our full report on the changes that several observers noticed in the harbor in year {i}.</p>'
    for i in range(3)
)


def suggestions(label, start):
    labels = "".join("<li>" + THEME.format(n=i) + "</li>" for i in range(start, start + 3))
    return f"<h2>{label}</h2><ul>{labels}</ul>"


def page(body, area="article"):
    return f"<{area}>{START}{body}</{area}>"


def pair(first="Don't miss:", second="Read next:", extra=END):
    return page(suggestions(first, 0) + BETWEEN + FURTHER + suggestions(second, 3) + extra)


def question():
    return page("<h2>What other travel articles can I read?</h2>" + CARDS + "<h2>New arrivals</h2>" + END)


def ending(label):
    return page(BETWEEN + f"<h2>{label}</h2><ul>{TOPICS}</ul>")


def examine(source, **kwargs):
    return filter_document(source, input_format="html", article_body=True, **kwargs)


def reviewed(report):
    return [d for d in report.decisions if "story_recommendations" in d.evidence]


class RecommendedStoriesTests(unittest.TestCase):
    def test_separate_two_invitations_inside_an_article(self):
        for a, b in (("Don't miss", "Read next"), ("Kaçırmayın", "Bunları da okuyun")):
            report = examine(pair(a, b))
            self.assertNotIn("schedule", report.text)
            self.assertEqual(report.text, "\n\n".join(s[3:-4] for s in (START, BETWEEN, FURTHER, END)))
            self.assertTrue(all(d.reasons == ("related_links",) and d.action == "review"
                                for d in reviewed(report)))
            self.assertIn("schedule", filter_document(pair(a, b), input_format="html").text)
        source = pair()
        self.assertEqual(examine(source).decisions, comparison_decisions(source, "html")[2])

    def test_abstain_if_the_structure_is_incomplete(self):
        source = pair()
        for variant in (
            pair("Sources"), pair("Don't miss", "Don't miss"), pair("The new season", "Read next"),
            source.replace(BETWEEN, ""), source.replace(FURTHER, BETWEEN),
            source.replace("0 season", "1 season"), source.replace("0 season", "3 season"),
            source.replace("0 season", "DOI 10.1234/test"), source.replace("0 season", "team@example.org"),
            source.replace("0 season", "<code>field</code>"), source.replace("0 season", "<button>OK</button>"),
            source.replace("<ul>", "<ul><li>One more entry</li>", 1),
            source.replace(END, "<div>" + END + "</div>"),
            pair("Kaçırmayın", "Bunları da okuyun", "<aside>" + END + "</aside>"),
        ):
            with self.subTest(variant=variant[120:220]):
                self.assertFalse(reviewed(examine(variant, mask_contacts=False)))

    def test_a_trial_offer_also_needs_a_feed_and_separate_links(self):
        source = pair(extra=TAIL)
        self.assertNotIn("your trial", examine(source).text)
        self.assertEqual(len(reviewed(examine(source))), 9)
        for variant in (TAIL.split("<ul>")[0], TAIL.replace("latest news", "research"),
                        TAIL.replace("trial now", "new project")):
            self.assertIn("Click here", examine(pair(extra=variant)).text)

    def test_linked_headings_need_distinct_targets_and_reading_cues(self):
        source = question()
        short = source.replace(
            "Read our full report on the changes that several observers noticed in the harbor", "Read our notes"
        )
        self.assertFalse(reviewed(examine(short)))
        self.assertEqual(len(reviewed(examine(source))), 4)
        self.assertEqual(len(reviewed(examine(source.replace("article>", "main>")))), 4)
        self.assertIn("New arrivals", examine(source).text)
        for variant in (source.replace("/place/0", "/place/2"), source.replace("What other", "Where are the"),
                        source.replace("Read our", "We wrote our", 1), source.replace("year 1", "year 0"),
                        source.replace("year 1", "DOI 10.1234/test"), source.replace("h3", "h4"),
                        source.replace("articles", "documents")):
            self.assertFalse(reviewed(examine(variant)))

    def test_closing_directories_are_distinct_from_numbered_topics(self):
        for label in ("Editors' recommendations", "Most read stories of 2024", "Editörün seçtikleri"):
            report = examine(ending(label))
            self.assertEqual([d.kept_text for d in reviewed(report)], [""])
            self.assertNotIn(label, report.text)
        for label in ("Most read stories of 2024 and 2025", "Not our most read stories", "The 2024 survey"):
            self.assertIn(label, examine(ending(label)).text)
        source = ending("Our most read stories")
        for variant in (source.replace("</ul>", "</ul>" + END), source.replace("</ul>", "<li>Data</li></ul>")):
            self.assertFalse(reviewed(examine(variant)))

    def test_keep_publication_information_intact(self):
        source = page(PUBLICATION)
        result = examine(source)
        self.assertEqual([d.block.text for d in reviewed(result)], ["Explore further"])
        self.assertIn("DOI 10.1234/example.123", result.text)
        for variant in (source.replace("DOI", "Volume"), source.replace("More information:", "Other"),
                        source.replace("The birds", "DOI: The birds")):
            self.assertIn("Explore further", examine(variant).text)
