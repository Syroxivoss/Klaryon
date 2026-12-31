"""A marquee of a few repeated words no longer splits a landing page."""

import unittest

from klaryon import filter_document


def section(title, n):
    return (f"<h2>{title}</h2><p>Section {n} explains how members join a voice room, share a screen and invite "
            f"friends without calling anyone, so the whole group can drop in whenever they are free.</p>")


class TickerRunTest(unittest.TestCase):
    def extract(self, words, repeats):
        marquee = "".join(f"<p>{w}</p>" for _ in range(repeats) for w in words)
        page = ("<html><body><div>" + section("Make chats fun", 1) + section("Stream together", 2) + marquee
                + section("See who is around", 3) + section("Play together", 4) + "</div></body></html>")
        return filter_document(page, input_format="html", article_body=True).text

    def test_repeated_words_do_not_end_the_body(self):
        text = self.extract(["talk", "play", "chat", "hang out"], 4)
        self.assertIn("Section 1 explains", text)
        self.assertIn("Section 4 explains", text)

    def test_distinct_short_lines_are_unchanged(self):
        words = [f"Label {i}" for i in range(16)]
        old = self.extract(words, 1)
        self.assertNotIn("Label 3", old)
