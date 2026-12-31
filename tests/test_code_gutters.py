"""A line-number gutter rendered flush against the code no longer glues numbers to the first word."""

import unittest

from klaryon import filter_document

PROSE = ("Create a new file called send_sms.py anywhere on your machine and paste in the following code, "
         "then replace the placeholder values with the credentials from your account dashboard.")


def numbered(lines):
    return "".join(f'<div><span class="ln">{n}</span><span>{line}</span>\n</div>' for n, line in enumerate(lines, 1))


class CodeGutterTest(unittest.TestCase):
    def extract(self, code):
        page = (f"<html><body><main><h1>Send a message</h1><p>{PROSE}</p><pre>{code}</pre>"
                f"<p>{PROSE.replace('Create', 'Save')}</p></main></body></html>")
        return filter_document(page, input_format="html", article_body=True).text

    def test_numbers_are_separated_from_the_code(self):
        text = self.extract(numbered(["import os", "from client import Client", "", "client = Client()"]))
        self.assertIn("1 import os", text)
        self.assertIn("2 from client import Client", text)
        self.assertNotIn("1import", text)

    def test_numbered_data_is_unchanged(self):
        text = self.extract("1 apple\n2 banana\n3 cherry")
        self.assertIn("1 apple\n2 banana\n3 cherry", text)


if __name__ == "__main__":
    unittest.main()
