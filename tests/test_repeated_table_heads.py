"""A specification that repeats the same header row over each of its tables keeps every copy."""

import unittest

from klaryon import filter_document

HEAD = ("<tr><th>Attribute</th><th>Data Type</th><th>Description</th><th>Requirement</th></tr>")
SECTIONS = {
    "Basic data": [("item_id", "String", "Merchant product identifier", "Required"),
                   ("title", "String", "Product title shown to shoppers", "Required"),
                   ("gtin", "String", "Universal product identifier", "Optional")],
    "Media": [("image_url", "URL", "Main product image address", "Required"),
              ("video_url", "URL", "Product video address", "Optional"),
              ("model_url", "URL", "Three dimensional model address", "Optional")],
}


class RepeatedTableHeadTest(unittest.TestCase):
    def page(self):
        parts = ["<html><body><main><h1>Product feed specification</h1>"
                 "<p>Each table below groups the attributes of one category and says whether a merchant must send them.</p>"]
        for heading, rows in SECTIONS.items():
            parts.append(f"<h2>{heading}</h2><p>These attributes describe the {heading.lower()} of every product "
                         "in the feed and are checked when the feed is uploaded.</p><table>" + HEAD)
            parts.extend("<tr>" + "".join(f"<td>{c}</td>" for c in row) + "</tr>" for row in rows)
            parts.append("</table>")
        parts.append("<p>Send the feed again whenever a price or stock level changes, so shoppers see current data.</p>"
                     "</main></body></html>")
        return "".join(parts)

    def test_every_table_keeps_its_header_row(self):
        result = filter_document(self.page(), input_format="html", article_body=True)
        self.assertEqual(result.text.count("Attribute Data Type Description Requirement"), 2)

    def test_repeated_table_rows_are_still_removed(self):
        page = self.page().replace("Product video address", "Merchant product identifier").replace(
            "video_url", "item_id").replace("<td>URL</td><td>Merchant", "<td>String</td><td>Merchant").replace(
            "item_id</td><td>URL", "item_id</td><td>String")
        result = filter_document(page, input_format="html", article_body=True)
        self.assertEqual(result.text.count("item_id String Merchant product identifier Required"), 1)


if __name__ == "__main__":
    unittest.main()
