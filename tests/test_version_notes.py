"""Reference documentation keeps a version note under every entry it applies to."""

import unittest

from klaryon import filter_document

NOTE = "Changed in version 3.2: Allow strings for indent in addition to integers."
ENTRIES = [
    ("json.dumps(obj, indent=None)", "Serialize obj to a JSON formatted string using the conversion table, "
                                     "with the same meaning for every argument as in the function above."),
    ("class json.JSONEncoder(indent=None)", "Extensible JSON encoder for Python data structures, which "
                                            "supports dictionaries, lists, strings, numbers and constants."),
]


class VersionNoteTest(unittest.TestCase):
    def test_the_same_version_note_under_two_entries_is_kept_twice(self):
        body = "".join(f"<dl><dt>{sig}</dt><dd><p>{text}</p><p>If indent is a non-negative integer, array "
                       f"elements and object members are pretty-printed with that indent level.</p>"
                       f"<ul><li>{NOTE}</li></ul><p>The default separators depend on the indent.</p></dd></dl>"
                       for sig, text in ENTRIES)
        page = (f"<html><body><main><h1>json</h1><p>{ENTRIES[0][1]}</p>{body}"
                f"<p>{ENTRIES[1][1].replace('Extensible', 'A simple')}</p></main></body></html>")
        result = filter_document(page, input_format="html", article_body=True)
        self.assertEqual(result.text.count(NOTE), 2)


if __name__ == "__main__":
    unittest.main()
