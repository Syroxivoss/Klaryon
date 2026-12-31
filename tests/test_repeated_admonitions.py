"""Documentation keeps the title of every note box, such as each "Warning", not only the first."""

import unittest

from klaryon import filter_document

SECTIONS = [
    ("Session objects", "A session keeps parameters across requests and reuses the same connection, "
                        "which makes repeated requests to one host much faster.",
     "Closing the session releases its connections, so close it when you are done."),
    ("Streaming uploads", "You can stream a large file without reading it into memory first, which keeps "
                          "the memory use of the program low.",
     "Open the file in binary mode, or the length that is sent may be wrong."),
    ("Timeouts", "Most requests to outside servers should have a timeout attached, in case the server is "
                 "not responding in time.",
     "Without a timeout, your program may hang for minutes or even hours."),
]


class RepeatedAdmonitionTest(unittest.TestCase):
    def test_every_warning_title_is_kept(self):
        body = "".join(f'<h2>{h}</h2><p>{p}</p><div class="admonition"><p>Warning</p><p>{w}</p></div>'
                       for h, p, w in SECTIONS)
        closing = ("<p>The next chapter covers authentication, where sessions and timeouts work together "
                   "to keep credentials safe across many requests.</p>")
        page = f"<html><body><main><h1>Advanced usage</h1>{body}{closing}</main></body></html>"
        result = filter_document(page, input_format="html", article_body=True)
        self.assertEqual(result.text.count("Warning"), 3)
        self.assertIn(SECTIONS[-1][2], result.text)

    def test_a_repeated_ordinary_line_is_still_removed(self):
        body = "".join(f"<h2>{h}</h2><p>{p}</p><p>Back to top</p>" for h, p, _ in SECTIONS)
        page = f"<html><body><main><h1>Advanced usage</h1>{body}</main></body></html>"
        result = filter_document(page, input_format="html", article_body=True)
        self.assertLessEqual(result.text.count("Back to top"), 1)


if __name__ == "__main__":
    unittest.main()
