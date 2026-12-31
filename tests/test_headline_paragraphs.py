"""Linked headlines set as paragraphs over the summaries a front page keeps."""

import unittest

from klaryon import filter_document
from klaryon.quality import _UI

STORIES = [
    ("Linux Adds A New Minor Performance Optimization For Event Polling",
     "The event poll code for efficient input multiplexing got a small change that trims the work done on each wake up."),
    ("Budgie Brings Improved Wayland Compositor Integration",
     "Out today is a minor update to this open source desktop, with better support for the new compositor and fixes."),
    ("Agent Framework Introduces A Modern C++ Interface For Local Agents",
     "The open source framework for building agents that run on local hardware now ships a modern interface for C++."),
    ("FreeBSD Stays On Track With Better WiFi And Desktop Install Options",
     "The effort around improving the system on laptops continues at full speed, with wireless drivers and installers."),
]


def front(dateline=True):
    body = ""
    for n, (title, summary) in enumerate(STORIES):
        body += f"<p><a href='/news/{n}'>{title}</a></p>"
        if dateline:
            body += f"<p>7 March 0{n}:13 AM EST - Desktop - <a href='/c/{n}'>Topic {n}</a> - {n + 2} Comments</p>"
        body += f"<p>{summary}</p>"
    return ("<html><body><nav><a href='/'>Home</a></nav><main><article><h1>Latest news</h1>"
            f"{body}</article></main><footer><a href='/terms'>Terms</a></footer></body></html>")


def read(source):
    return filter_document(source, input_format="html", article_body=True).text


class HeadlineParagraphTest(unittest.TestCase):
    def test_headlines_over_datelines_and_summaries_are_kept(self):
        text = read(front())
        for title, summary in STORIES:
            self.assertIn(title, text)
            self.assertIn(summary, text)

    def test_related_links_inside_a_story_stay_out(self):
        text = read(front(dateline=False))
        self.assertNotIn(STORIES[1][0], text)

    def test_shopping_buttons_are_interface_text(self):
        self.assertTrue(_UI.match("View On Amazon $29 View On Target $21"))
        self.assertFalse(_UI.match("Shop at the farmers market on Saturday mornings because the bread sells out."))


if __name__ == "__main__":
    unittest.main()
