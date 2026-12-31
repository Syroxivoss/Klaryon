"""A guide that repeats the same command under two headings keeps both copies."""

import unittest

from klaryon import filter_document

CODE = "npm install --save example-client"
PROSE = ("Install the client library before you write any code, so that every later step can import it "
         "and the examples run exactly as they are shown on this page.")


class RepeatedCodeTest(unittest.TestCase):
    def test_the_same_command_in_two_sections_is_kept_twice(self):
        page = ("<html><body><main><h1>Quickstart</h1>"
                f"<h2>Install on macOS</h2><p>{PROSE}</p><pre><code>{CODE}</code></pre>"
                f"<h2>Install on Linux</h2><p>{PROSE.replace('Install', 'Set up')}</p><pre><code>{CODE}</code></pre>"
                f"<p>{PROSE.replace('before', 'once, before')}</p></main></body></html>")
        result = filter_document(page, input_format="html", article_body=True)
        self.assertEqual(result.text.count(CODE), 2)

    def test_repeated_paragraphs_are_still_removed(self):
        page = (f"<html><body><main><h1>Quickstart</h1><p>{PROSE}</p><p>{PROSE}</p>"
                f"<p>{PROSE.replace('before', 'once, before')}</p></main></body></html>")
        result = filter_document(page, input_format="html", article_body=True)
        self.assertEqual(result.text.count(PROSE), 1)


if __name__ == "__main__":
    unittest.main()
