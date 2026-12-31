"""Descriptions cut off from a run of entries the page already keeps."""

import unittest

from klaryon import filter_document

SHOWS = [
    ("Living on Blockchain", "Living on Blockchain removes the jargon from the chain and explains what it means for people at work."),
    ("Taking Your Time", "Welcome to the podcast where we help you with time saving tips, small habits and simple principles."),
    ("Data Leadership Lessons", "Each week a data leader shares one lesson about building teams that people actually want to join."),
    ("The Town Haul", "Two neighbours talk about small town life, local business and the projects that keep a town going."),
    ("Solar Outsiders", "A plain talk about rooftop solar, the cost of panels and what owners learn in their first winter."),
    ("Wicked Problems", "Wicked Problems is a show about climate technology and the people who turn research into products."),
]
LATER = [
    ("Boom on the Blockchain", "The chief of an energy firm discusses with his guests how ledgers can track power across the grid."),
    ("After Hours", "The After Hours podcast is a friendly chat in the server room about racks, cables and long nights."),
]


def entry(n, name, text, article=True):
    head = f"<article><h3><a href='/show/{n}'>{name}</a></h3></article>"
    return head + f"<p>{text}</p>"


def page(later_links=True, shows=SHOWS):
    links = "".join(f"<p><a href='https://example.org/episode/{k}'>https://example.org/episode/{k}</a></p>" for k in range(6))
    body = "".join(entry(n, *s) for n, s in enumerate(shows))
    body += links if later_links else ""
    body += "".join(entry(n + 10, *s) for n, s in enumerate(LATER))
    return ("<html><body><nav><a href='/'>Podcasts</a></nav><main><h1>Technology podcasts</h1>"
            f"{body}</main><footer><a href='/terms'>Terms</a></footer></body></html>")


class PatternContinuationTest(unittest.TestCase):
    def test_descriptions_after_a_link_block_are_kept(self):
        text = filter_document(page(), input_format="html", article_body=True).text
        for _, description in SHOWS + LATER:
            self.assertIn(description, text)


    def test_a_short_run_does_not_extend(self):
        text = filter_document(page(shows=SHOWS[:3]), input_format="html", article_body=True).text
        self.assertNotIn(LATER[0][1], text)


if __name__ == "__main__":
    unittest.main()
