"""News index pages whose story cards print a byline and a date between headline and summary."""

import unittest

from klaryon import filter_document, quality

STORIES = [
    ("Rural broadband grants reach the last mountain villages", "Ana Ruiz", "Dec 17, 2025",
     "The new funding round connects about four thousand homes that never had a wired line before."),
    ("Streaming prices rise again for the third year in a row", "Tom Hale", "Dec 16, 2025",
     "Most services raised their monthly plans this autumn, and bundles now cost more than cable did."),
    ("What the new sports network means for weekend viewers", "Lee Park", "Dec 15, 2025",
     "The relaunched channel carries college games again, but only on two of the largest providers."),
    ("Why satellite internet finally became fast enough for work", "Mia Stone", "Dec 12, 2025",
     "Lower orbits cut the delay so much that video calls and online games now work without trouble."),
    ("A guide to choosing a router for a large family house", "Sam Okoro", "Dec 10, 2025",
     "Mesh systems cost more at first, yet they keep every room covered and are easy to set up alone."),
    ("How many people forget to cancel a free streaming trial", "Ola Berg", "Dec 8, 2025",
     "Our survey found that one viewer in three kept paying for a service they meant to try for a week."),
]


def card(i, title, author, date, summary):
    return (f"<div class='columns'><div class='post-block'><div class='image'><a href='/news/{i}'>"
            f"<img src='/i/{i}.webp' alt='Picture {i}'></a></div>"
            f"<div class='title'><h4><a href='/news/{i}'>{title}</a></h4></div>"
            f"<div class='author-area'><div class='avatar'><a href='/author/{i}'><img src='/a/{i}.png' alt=''></a></div>"
            f"<div class='name'>By <a href='/author/{i}' rel='author'>{author}</a></div>"
            f"<div class='date'>{date}</div></div><p class='excerpt'> {summary} </p></div></div>")


def page():
    cards = "".join(card(i, *story) for i, story in enumerate(STORIES))
    return ("<html><body><header><nav><a href='/'>Home</a> <a href='/news'>News</a> <a href='/deals'>Deals</a>"
            "</nav></header><article><div class='row'><h1>Streaming news from industry experts</h1>"
            "<p>Our experts dig into the latest trends and important news in streaming and television.</p>"
            "<h2>Our latest industry news articles</h2>"
            "<p>Streaming and TV move fast. Let our experts help you know what to expect when services change.</p>"
            f"</div><div class='row'>{cards}</div></article>"
            "<footer><a href='/privacy'>Privacy</a></footer></body></html>")


def card_rows(source):
    """Texts the card rule marks as neutral while the page is read."""
    found = []
    original = quality._card_links

    def spy(rows, skip):
        result = original(rows, skip)
        found.append({rows[i].block.text.strip() for i in result})
        return result

    quality._card_links = spy
    try:
        filter_document(source, input_format="html", article_body=True)
    finally:
        quality._card_links = original
    return set().union(*found)


class StoryCardTest(unittest.TestCase):
    def test_headline_byline_and_date_are_card_parts(self):
        marked = card_rows(page())
        for title, author, date, _summary in STORIES:
            self.assertIn(title, marked)
            self.assertIn(date, marked)
            self.assertIn(f"By {author}", marked)

    def test_every_story_summary_is_kept(self):
        text = filter_document(page(), input_format="html", article_body=True).text
        for title, _author, _date, summary in STORIES:
            self.assertIn(summary, text)
            self.assertIn(title, text)

    def test_topic_tag_lines_do_not_join_a_card(self):
        # A fully linked tag line under the headline is no byline, so the headline does not
        # reach the summary through it.
        source = page().replace("<div class='name'>By <a href='/author/", "<div class='name'><a href='/tag/")
        source = source.replace("rel='author'>", ">", ).replace("<div class='date'>", "<div class='date' hidden>")
        marked = card_rows(source)
        for title, _author, _date, _summary in STORIES:
            self.assertNotIn(title, marked)
