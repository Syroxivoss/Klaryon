"""Keep cookie preference controls out of the competition for the article body."""
import unittest

from klaryon import filter_document
from klaryon.quality import comparison_decisions


STORY = (
    "<p>The expedition began in the early morning when the guide returned with the last boat.</p>"
    "<p>After checking the weather everyone agreed to follow the eastern shore until the next village.</p>"
)
EXPLANATION = (
    "<p>Our site uses cookies to remember the pages you selected during your last visit. "
    "These options control how the website stores and processes information about your preferences.</p>"
)
DETAILS = (
    "<p>Some of these settings help us decide which messages should appear on your next visit.</p>"
    "<p>Other settings allow the site to remember your chosen language between visits.</p>"
)
ACTIONS = "<button>Accept all</button><button>Reject all</button>"


def window(fields='class="privacy-modal"', body=EXPLANATION + DETAILS, actions=ACTIONS):
    return f"<div {fields}>{body}{actions}</div>"


def examine(source, **kwargs):
    return filter_document(source, input_format="html", article_body=True, **kwargs)


def consent(result):
    return [d for d in result.decisions if d.reasons == ("article_consent",)]


class CookieWindowTests(unittest.TestCase):
    def test_window_purposes_in_mixed_case_class_and_id_names(self):
        for fields in ('class="cookieDialog"', 'id="ONETRUST_privacy-panel"', 'class="Gizlilik-Banner"',
                       'id="ÇerezNotice"', 'class="confidentialité_manager"', 'id="DatenschutzModal"',
                       'class="privacidade-popup"', 'id="privacidad_bar"'):
            doc = examine(f"<main>{window(fields)}<article>{STORY}</article></main>")
            with self.subTest(fields=fields):
                self.assertTrue(consent(doc))
                self.assertEqual(doc.text, examine(STORY).text)

    def test_window_is_removed_on_a_page_without_prose_of_its_own(self):
        links = "".join(f"<li><a href='/r/{n}'>Recipe number {n}</a></li>" for n in range(4))
        source = f"<body><h1>Tomato sauces</h1><ul>{links}</ul>{window()}</body>"
        result = examine(source)
        self.assertNotIn("Our site uses cookies", result.text)
        self.assertNotIn("chosen language", result.text)
        self.assertTrue(consent(result))

    def test_preference_center_inside_a_consent_window_is_part_of_it(self):
        banner = ("<h2>We care about your privacy</h2>" + EXPLANATION
                  + "<p>Accept All Reject All Show Purposes</p>")
        center = window('class="privacy-preference-center"',
                        actions="<button>Reject all</button><button>Confirm my choices</button>")
        source = f"<body><div class='cookie-consent-sdk'>{banner}{center}</div><main>{STORY}</main></body>"
        result = examine(source)
        self.assertEqual(result.text, examine(STORY).text)
        self.assertIn("We care about your privacy", [d.block.text for d in consent(result)])

    def test_article_wins_against_a_longer_consent_window(self):
        for where in (0, 1):
            pieces = [window(), f"<article>{STORY}</article>"]
            if where:
                pieces.reverse()
            source = "<main>" + "".join(pieces) + "</main>"
            result = examine(source)
            self.assertEqual(result.text, examine(STORY).text)
            self.assertGreaterEqual(len(consent(result)), 3)
            self.assertTrue(all(d.action == "review" for d in consent(result)))
            self.assertEqual(comparison_decisions(source, "html")[2], result.decisions)
            self.assertFalse(consent(filter_document(source, input_format="html")))

    def test_interruption_does_not_break_a_story(self):
        for attrs in ['id="cookieBanner"', 'class="cookie_preferences"', 'role="dialog"']:
            src = STORY.replace("</p><p>", "</p>" + window(attrs) + "<p>")
            observed = examine(f"<article>{src}</article>", review_repeats=True, preserve_math=True)
            self.assertEqual(observed.text, examine(STORY).text)
            self.assertNotIn("privacy-modal", repr(observed))

    def test_articles_about_privacy_and_unconfirmed_controls(self):
        for content in [window('class="privacy-policy"'), window(body=STORY), window(actions=""),
                        window(actions="<p>Accept all</p>"), window(actions="<p>Accept all.</p>"),
                        window(actions="<p>Accept all</p><p>Accept all</p>"),
                        window(body=EXPLANATION + "<pre>save(options)</pre>"),
                        window(body=EXPLANATION + "<h1>Collecting consent</h1>"),
                        window(body=EXPLANATION + "<article>" + DETAILS + "</article>")]:
            self.assertFalse(consent(examine(f"<main>{STORY}{content}</main>")))
        self.assertFalse(consent(examine(window())))
        self.assertIn("Our site uses cookies", examine(window()).text)

    def test_recover_introduction_above_topic_links(self):
        headline = "<h1>The northern lake survey</h1>"
        byline = '<p class="author"><a href="/a">By River Team</a></p>'
        published = '<p itemprop="datePublished">May 8, 2024</p>'
        lead = (
            "<h2>Although the water level did not rise during the winter, "
            "the islands remained inaccessible for the entire season.</h2>"
        )
        tags = '<ul><li><a href="/one">Fieldwork</a></li><li><a href="/two">Winter</a></li></ul>'
        for info, expected in [(byline + published, True), (byline, False), (published, False),
                               (byline + published.replace("2024", "unknown"), False)]:
            src = f"<article>{headline}{info}{lead}{tags}{STORY}</article>"
            result = examine(src)
            self.assertEqual("Although the water" in result.text, expected)
            self.assertNotIn("Fieldwork", result.text)


class ButtonRowTests(unittest.TestCase):
    """A row of several consent buttons read as one line still marks the window."""

    ROW = ('<p><button>Accept</button> <button>Deny</button> <button>View preferences</button> '
           '<button>Save preferences</button></p>')

    def test_row_of_choices_marks_window(self):
        doc = examine(f'<main>{window("role=dialog", actions=self.ROW)}<article>{STORY}</article></main>')
        self.assertTrue(consent(doc))
        self.assertNotIn("uses cookies", doc.text)
        self.assertIn("eastern shore", doc.text)

    def test_one_repeated_choice_is_not_a_row(self):
        row = "<p><button>Accept</button> <button>Accept</button></p>"
        doc = examine(f'<main>{window("role=dialog", actions=row)}<article>{STORY}</article></main>')
        self.assertFalse(consent(doc))
