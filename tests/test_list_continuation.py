"""Sentence items that continue a list the page keeps."""

import unittest

from klaryon import filter_document

INTRO = [
    "Let me be the first to welcome you to the zero waste community, and I am so glad you are here today.",
    "No one is perfectly zero waste, and we are all just doing the best we can with what we have at home.",
    "Here is a huge list of all of my blog posts for beginners, sorted in the order I suggest reading them.",
]
ITEMS = [
    "The first post you should read explains what zero waste means and why the circular economy matters.",
    "<a href='/tips'>Here are my top four tips for beginners who want</a> to start this week.",
    "<a href='/five'>Next up is all about the five Rs: refuse, reduce,</a> reuse, recycle and rot.",
    "Going zero waste might mean <a href='/cook'>cooking more at home</a>, so here are my favourite easy recipes.",
]
PLAIN = [
    "Here are my top four tips for beginners who want to start this week.",
    "Next up is all about the five Rs: refuse, reduce, reuse, recycle and rot.",
    "Going zero waste might mean cooking more at home, so here are my favourite easy recipes.",
]


def page(items):
    return ("<html><body><nav><a href='/'>Home</a></nav><div><h1>Posts for beginners</h1>"
            + "".join(f"<p>{p}</p>" for p in INTRO) + "<ul>" + "".join(f"<li>{x}</li>" for x in items)
            + "</ul></div><footer><a href='/terms'>Terms</a></footer></body></html>")


def read(source):
    return filter_document(source, input_format="html", article_body=True).text


class ListContinuationTest(unittest.TestCase):
    def test_sentence_items_after_a_kept_item_are_kept(self):
        text = read(page(ITEMS))
        for sentence in PLAIN:
            self.assertIn(sentence, text)

    def test_a_short_label_ends_the_list(self):
        items = ITEMS[:1] + ["<a href='/more'>More posts</a>"] + ITEMS[1:]
        self.assertNotIn(PLAIN[0], read(page(items)))


if __name__ == "__main__":
    unittest.main()
