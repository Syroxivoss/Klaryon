"""Protect labeled facts and distinguish a closing comment prompt from a question."""

from dataclasses import replace
import unittest

from klaryon import filter_blocks, filter_document
from klaryon.html import extract_html


FIRST = "<p>The walking route follows the eastern shore of a small lake near the village.</p>"
SECOND = "<p>The paths near the old observatory are open to visitors throughout the year.</p>"
LINE = "<strong>Distance:</strong> 12 km <b>Duration:</b> 3 hours"
SOURCES = ' <b>Map:</b> <a href="https://atlas.example/">atlas.example</a>'
ASK = "<h3>What do you think?</h3>"
COUNT = "<p>Comments (12)</p>"


def page(lead="", body=FIRST + SECOND, tail=""):
    return f"<article><h1>Scenic route</h1>{lead}{body}{tail}</article>"


def select(html, **options):
    return filter_document(html, input_format="html", article_body=True, **options)


def facts(html):
    return [d.kept_text for d in select(html).decisions if d.reasons == ("article_facts",)]


def comments(html):
    return [d.block.text for d in select(html).decisions if d.reasons == ("article_comments",)]


class ArticleEdgeTests(unittest.TestCase):
    def test_structured_lead_is_kept_with_both_values(self):
        for row in (LINE, LINE.replace(":</strong>", "：</strong>"),
                    LINE.replace(" <b>", "<br><b>"), LINE + SOURCES, LINE.replace("Distance", "İrtifa"),
                    "<b>Mesafe:</b> 12 km <strong>Süre:</strong> 3 saat"):
            with self.subTest(row=row):
                raw = page(f"<p>{row}</p>")
                plain = extract_html(raw)
                marked = extract_html(raw, article_body=True)
                self.assertEqual([replace(b, article=None) for b in marked], plain)
                self.assertEqual(facts(raw), [plain[1].text])
                self.assertEqual(filter_blocks(marked, web=True), select(raw))
                self.assertTrue(select(raw).text.startswith(plain[1].text + "\n\n"))
                self.assertNotIn(plain[1].text, filter_document(raw, input_format="html").text)
                self.assertEqual(select(raw, mode="english").text, select(raw).text)

    def test_fields_need_labels_values_and_an_unlinked_number(self):
        for row in (
            "Distance: 12 km Duration: 3 hours", "<b>Distance:</b> 12 km",
            LINE.replace("Duration", "distance"), LINE.replace("12 km", ""),
            LINE.replace("km ", "km"), LINE.replace("12", "ten").replace("3", "two"),
            LINE.replace("12 km", "<q>12 km</q>"), LINE.replace("3 hours", "<code>3</code>"),
            LINE.replace("Duration", "Updated"), LINE.replace("Duration", "Published by"),
            LINE.replace("Distance", "Click here"), LINE.replace("12 km", "Subscribe"),
            LINE.replace("12 km", "mail@example.org"), LINE.replace("Distance:", "Distance"),
            "From the guide " + LINE, LINE + " <b>Other:</b>",
        ):
            with self.subTest(row=row):
                self.assertEqual(facts(page(f"<p>{row}</p>")), [])

    def test_links_need_matching_domains_and_an_independent_pair_of_fields(self):
        for row in (
            "<b>Time spent:</b> 39 min" + SOURCES, LINE + SOURCES.replace("https://", "mailto:"),
            LINE + SOURCES.replace("https://atlas", "https://other"),
            LINE + SOURCES.replace("https://", ""),
            LINE + SOURCES.replace('href=', 'rel="sponsored" href='),
            LINE + SOURCES.replace('href=', 'download href='),
            LINE + SOURCES.replace("atlas.example/", "atlas.example/?ref=promo"),
            LINE + SOURCES.replace(">atlas", ">See atlas"),
            LINE + SOURCES.replace("atlas.example</", "atlas.example/article</"),
            LINE.replace("12 km", '<a href="/item">12 km</a>') + SOURCES,
        ):
            with self.subTest(row=row):
                self.assertEqual(facts(page(f"<p>{row}</p>")), [])
        self.assertEqual(facts(page(f'<p class="sponsored">{LINE}</p>')), [])

    def test_fields_need_local_support_before_body(self):
        lead = f"<p>{LINE}</p>"
        for html in (page(lead, FIRST), page(lead, FIRST * 2), page(tail=lead),
                     page(body=FIRST + lead + SECOND + FIRST),
                     page(lead, "<h2>Details</h2>" + FIRST + SECOND),
                     page(lead, FIRST + "</article><article>" + SECOND),
                     page(lead).replace("article", "main")):
            self.assertEqual(facts(html), [])
        notice = '<p class="no-js">Enable JavaScript to view the map.</p>'
        self.assertEqual(facts(page(lead, FIRST + notice + SECOND)), ["Distance: 12 km Duration: 3 hours"])

    def test_invitation_and_counter_must_close_an_article_together(self):
        for label, count in (("What do you think?", "Comments (12)"),
                             ("Siz ne düşünüyorsunuz?", "3 yorum"),
                             ("Leave a reply", "No comments"),
                             ("Deja un comentario", "Comentarios")):
            # The second row may already be in review for lying outside the body.
            source = page(tail=f"<h3>{label}</h3><p>{count}</p>")
            self.assertIn(label, comments(source))
            self.assertNotIn(label, select(source).text)
            self.assertNotIn(count, select(source).text)
        for tail in (ASK, ASK + COUNT + "<p>A final point.</p>", ASK + "<p>Results</p>",
                     ASK.replace("What do you think?", "Discussion") + COUNT,
                     ASK.replace("What", "<q>What</q>") + COUNT, ASK + "</article><article>" + COUNT,
                     ASK + '<p><a href="/feedback">Comments</a></p>'):
            self.assertEqual(comments(page(tail=tail)), [])
        self.assertEqual(comments(page(body=FIRST, tail=ASK + COUNT)), [])
        self.assertEqual(comments(page(body=FIRST + ASK + COUNT + SECOND)), [])
