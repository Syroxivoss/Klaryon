"""Separate embedded reaction lists while keeping reporting and quotations intact."""

import unittest

from klaryon import filter_document
from klaryon.quality import comparison_decisions


LEAD = (
    "<p>The county has released the first maps of its river system after surveying villages at both ends of the valley.</p>"
    "<p>Residents had reported new sand banks near the shore, where several mature trees fell into the water last winter.</p>"
    "<p>The latest inspection did not identify any damage to the bridge or the paths leading to the railway station.</p>"
)
TITLE = "<h2>Social media posts</h2>"
REACTION = "<p>Readers responded with their own observations about the river after the county released the maps.</p>"
SECOND = "<h2>Survey methods</h2><p>The winter survey continued for three months, with fresh data collected each week from the same positions.</p>"


def post(i, *, host="x.com", handle=None, body=None):
    user = handle or f"local{i}"
    body = body or f"<p>There are {i} old trees on the bypass near the railway station.</p>"
    return (f'<blockquote class="twitter-tweet">{body}— Field club (@{user}) '
            f'<a href="https://{host}/{user}/status/{300000 + i}">April 3, 2025</a></blockquote>')


def batch(n=4):
    return "".join(post(i) for i in range(n))


def doc(posts, before=TITLE, after=SECOND):
    return f"<article>{LEAD}{before}{posts}{after}</article>"


def read(source, **options):
    return filter_document(source, input_format="html", article_body=True, **options)


class PostRunTests(unittest.TestCase):
    def test_feed_identity_does_not_depend_on_publisher(self):
        reference = read(doc(batch()))
        self.assertEqual(len(list(reference.review_posts())), 4)
        for host in ("river.example", "www.reports.example", "example.com.tr"):
            with self.subTest(host=host):
                markup = batch().replace("x.com", host).replace("twitter-tweet", "shared-status")
                result = read(doc(markup.replace("/status/", "/posts/")))
                self.assertEqual(result.decisions, reference.decisions)
                self.assertNotIn(host, repr(result))

    def test_separate_feed_with_dates_and_authors(self):
        source = doc(batch())
        result = read(source)
        self.assertEqual(result.text, read("<article>" + LEAD + SECOND + "</article>").text)
        posts = list(result.review_posts())
        self.assertEqual(len(posts), 4)
        for i, (text, credit) in enumerate(posts):
            self.assertEqual((text.action, credit.action), ("review", "review"))
            self.assertEqual(text.reasons, ("embedded_post",))
            self.assertIn(f"are {i} old trees", text.block.text)
            self.assertIn(f"(@local{i}) April 3, 2025", credit.block.text)
            self.assertIn("post_start", text.evidence)
            self.assertIn("post_feed", credit.evidence)
        self.assertNotIn("/status/", repr(result))
        self.assertIn("did not identify", result.text)
        self.assertEqual(comparison_decisions(source, "html")[2], result.decisions)

    def test_reaction_paragraph_stays_in_the_story(self):
        result = read(doc(batch(), REACTION, ""))
        self.assertEqual(len(list(result.review_posts())), 4)
        self.assertIn("Readers responded", result.text)
        self.assertNotIn("April 3", result.text)

    def test_plain_policies_are_unchanged(self):
        for mode in ("combined", "baseline", "english"):
            result = filter_document(doc(batch()), input_format="html", mode=mode)
            ordinary = filter_document(doc(batch()).replace("twitter-tweet", "interview"),
                                       input_format="html", mode=mode)
            self.assertEqual(result.text, ordinary.text)
            self.assertFalse(list(result.review_posts()))

    def test_preserve_interleaved_sources_and_ordinary_quotes(self):
        posts = post(0) + post(1) + LEAD + post(2) + post(3)
        for source in (doc(posts), doc(batch().replace("twitter-tweet", "interview")),
                       doc(batch(3)), doc(batch(), "", ""), doc(batch(), REACTION)):
            with self.subTest(source=source[:80]):
                result = read(source)
                self.assertFalse(list(result.review_posts()))
                self.assertIn("@local0", result.text)

    def test_protect_live_updates_and_repeated_or_malformed_sources(self):
        same = "".join(post(i, handle="observer") for i in range(5))
        for value in (same, batch().replace("300003", "300002"), batch().replace("@local2", "@other"),
                      batch().replace("April 3", "April 31"), batch().replace("/status/", "/stories/"),
                      batch().replace("x.com", "x.com.example"), batch().replace("https:", "http:"),
                      batch().replace("April 3", "date"), batch().replace("local3/status", "local2/status")):
            self.assertFalse(list(read(doc(value)).review_posts()))

    def test_a_brief_interruption_cannot_end_an_article_early(self):
        after = "<aside>Independent notices</aside>" + LEAD.replace("county", "agency")
        for gap in (after, "<p>Another observation follows.</p>" + SECOND):
            result = read(doc(batch(), REACTION, gap))
            self.assertFalse(list(result.review_posts()))
            self.assertIn("@local1", result.text)

    def test_no_detached_content_from_incomplete_or_private_quotes(self):
        for bad in (
            '<p>Write to staff@example.org for a size estimate.</p>',
            '<p>The reading was <code>width = 27</code> metres.</p>',
            '<p>Access details with a <button>Sign up</button> button.</p>',
        ):
            with self.subTest(body=bad):
                source = doc(batch(3) + post(3, body=bad))
                for mask in (True, False):
                    self.assertFalse(list(read(source, mask_contacts=mask).review_posts()))

    def test_preserve_existing_review_reasons_and_advertising_boundaries(self):
        photos = '<p><a href="/photos">Photos of the river at high tide</a></p>'
        posts = batch(2) + post(2, body=photos) + "<p>Advertisement</p>" + post(3)
        result = read(doc(posts))
        groups = list(result.review_posts())
        self.assertEqual(len(groups), 4)
        self.assertIn("Survey methods", result.text)
        self.assertIn("The winter survey continued for three months", result.text)
        self.assertIn("post_section", groups[0][0].evidence)
        link, credit = groups[2]
        self.assertIn(link.reasons, (("linked_structure",), ("web_ui",)))
        self.assertIn("orphaned_credit", credit.evidence)
        self.assertEqual(credit.reasons, ("article_metadata",))
        self.assertFalse(any("Advertisement" in d.block.text for g in groups for d in g))

    def test_html_attributes_and_date_text_must_agree(self):
        end = 'href="https://x.com/local3/status/300003"'
        for change in (
            'onclick="x" ' + end, 'hidden ' + end, 'rel="sponsored" ' + end,
            'role="button" ' + end, 'download ' + end,
            'href="https://x.com/local3/status/300001"',
        ):
            self.assertFalse(list(read(doc(batch().replace(end, change))).review_posts()))
        two = 'href="/wrong">April 3, 2025</a><a ' + end + "></a>"
        self.assertFalse(list(read(doc(batch().replace(end + ">April 3, 2025</a>", two))).review_posts()))

    def test_protect_an_unknown_or_one_sided_section(self):
        for heading in ("<h2>History</h2>", "<p>Social media posts</p>", "<h2>Survey</h2>"):
            self.assertFalse(list(read(doc(batch(), heading)).review_posts()))
        self.assertFalse(list(read(doc(batch(), TITLE, SECOND.replace("h2", "h3"))).review_posts()))

    def test_group_limits(self):
        for number in (2, 3, 4, 11, 12, 13, 22):
            with self.subTest(number=number):
                result = read(doc(batch(number)))
                self.assertEqual(len(list(result.review_posts())), number if 4 <= number <= 12 else 0)

    def test_multiple_titled_feeds_have_independent_posts(self):
        extra = "".join(post(i, host="twitter.com") for i in range(4, 8))
        heading = "<h2>Sosyal medyadan tepkiler</h2>"
        source = doc(batch(), after=SECOND + heading + extra)
        result = read(source)
        groups = list(result.review_posts())
        self.assertEqual(len(groups), 8)
        self.assertEqual([g[0].block.text.split()[2] for g in groups], list("01234567"))
        self.assertIn("Survey methods", result.text)
        self.assertNotIn("Sosyal medyadan", result.text)
