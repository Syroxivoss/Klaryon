import unittest

from klaryon import filter_document
from klaryon.streaming import reveal_fragments

LOADER = ("<script>function $app(d){var e=document,l=e.getElementById(\"app\"+d),"
          "g=e.getElementById(\"appph\"+d);g.parentNode.replaceChild(l,g)}</script>")
STORY = [
    "The museum opened a new wing for early photography on Saturday morning.",
    "Visitors can see more than two hundred prints made before the year 1900.",
    "The curators spent four years restoring the glass plates in the collection.",
    "Guided tours run every afternoon and are free for students and children.",
]


def page(loader=LOADER, number="7"):
    paragraphs = "".join(f"<p>{s}</p>" for s in STORY)
    return ("<html><body><header><a href='/'>Home</a></header><main><h1>Photography wing</h1>"
            "<span id=appph7><div class='skeleton' aria-busy=true>Loading...</div></span></main>"
            f"<footer>© 2025 City museum</footer>{loader}"
            f"<div id=app{number} style=display:none><article>{paragraphs}<span id=appph8></span></article></div>"
            "<div id=app8 style=display:none><p>Opening hours are posted at the main entrance of the museum.</p></div>"
            "<script>$app(7);$app(8)</script></body></html>")


def read(source):
    return filter_document(source, input_format="html", article_body=True).text


class AsyncFragmentTest(unittest.TestCase):
    def test_fragments_move_into_their_placeholders(self):
        source = page()
        moved = reveal_fragments(source)
        self.assertNotIn("Loading...", moved)
        self.assertLess(moved.index(STORY[0]), moved.index("City museum"))
        self.assertLess(moved.index(STORY[-1]), moved.index("Opening hours"))
        text = read(source)
        for sentence in STORY:
            self.assertIn(sentence, text)

    def test_without_the_loader_or_a_placeholder_nothing_moves(self):
        for source in (page(loader="<script>var x = 1;</script>"), page(number="9")):
            self.assertNotIn(STORY[0], reveal_fragments(source).split("<footer>")[0])


if __name__ == "__main__":
    unittest.main()
