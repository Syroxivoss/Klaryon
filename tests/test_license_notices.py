"""A documentation page's closing license notice is not part of its text."""

import unittest

from klaryon import filter_document

PROSE = [
    "FunctionGemma is a small model tuned for function calling, so that an application can turn a request "
    "into a structured call that its own code then runs.",
    "The model is meant to be fine-tuned for one task, such as controlling a phone, before it is used, "
    "because a general model of this size makes too many mistakes.",
    "Each call names a function and its arguments, and the application decides whether to run it and how "
    "to report the result back to the person who asked.",
]
NOTICE = ("Except as otherwise noted, the content of this page is licensed under the Creative Commons "
          "Attribution 4.0 License, and code samples are licensed under the Apache 2.0 License.")


class LicenseNoticeTest(unittest.TestCase):
    def test_the_page_license_notice_is_removed(self):
        page = ("<html><body><main><article><h1>FunctionGemma model overview</h1>"
                + "".join(f"<p>{p}</p>" for p in PROSE) + f"</article><p>{NOTICE}</p>"
                "<p>Last updated 2025-12-18 UTC.</p></main></body></html>")
        result = filter_document(page, input_format="html", article_body=True)
        self.assertIn(PROSE[-1], result.text)
        self.assertNotIn("licensed under", result.text)

    def test_a_sentence_about_licensing_in_the_text_stays(self):
        line = ("The weights are licensed under terms that allow commercial use, and the content of this page "
                "explains which uses are prohibited.")
        page = ("<html><body><main><article><h1>Model terms</h1>" + "".join(f"<p>{p}</p>" for p in PROSE)
                + f"<p>{line}</p></article></main></body></html>")
        result = filter_document(page, input_format="html", article_body=True)
        self.assertIn(line, result.text)


if __name__ == "__main__":
    unittest.main()
