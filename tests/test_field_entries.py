"""API reference fields, a name and type line over a one-sentence description, stay in the text."""

import unittest

from klaryon import filter_document

FIELDS = [
    ("idstring", "Unique identifier for the object."),
    ("amountinteger", "Amount intended to be collected by this payment."),
    ("currencyenum", "Three-letter currency code in lowercase."),
    ("customernullable string", "ID of the customer this payment is for, if one exists."),
    ("descriptionnullable string", "An arbitrary string attached to the object."),
    ("disputedboolean", "Whether the payment has been disputed."),
    ("refundedboolean", "Whether the payment has been fully refunded."),
]
LONG = ("Creates a new payment object for the given amount and currency. The request fails when the "
        "source cannot be charged, and the response then describes the reason so that you can retry.")


class FieldEntryTest(unittest.TestCase):
    def test_field_descriptions_between_linked_headings_are_kept(self):
        nav = "".join(f'<li><a href="/api/p{n}">Resource {n}</a></li>' for n in range(30))
        fields = "".join(f"<p>{name}</p><ul><li>{text}</li></ul>" for name, text in FIELDS)
        page = ("<html><body><nav><ul>" + nav + "</ul></nav><main>"
                '<h2><a href="#payments">Payments</a></h2>'
                "<p>The payment object represents a single attempt to move money into your account, "
                "and each attempt is recorded so that you can look it up again later.</p>"
                '<p><a href="#a">POST /v1/payments</a><a href="#b">GET /v1/payments/:id</a>'
                '<a href="#c">GET /v1/payments</a></p>'
                '<h2><a href="#object">The payment object</a></h2><h3>Attributes</h3>' + fields +
                '<h2><a href="#create">Create a payment</a></h2>'
                + "".join(f"<p>{LONG}</p>".replace("given", f"given {n}") for n in range(3))
                + "</main></body></html>")
        result = filter_document(page, input_format="html", article_body=True)
        for _, text in FIELDS[1:]:
            self.assertIn(text, result.text)

    def test_a_field_described_again_under_a_later_endpoint_is_kept(self):
        fields = "".join(f"<p>{name}</p><ul><li>{text}</li></ul>" for name, text in FIELDS)
        again = "".join(f"<p>{name}</p><ul><li>{text}</li></ul>" for name, text in FIELDS[3:])
        page = ("<html><body><main><h1>Payments</h1>"
                f"<p>{LONG}</p><h2>The payment object</h2><h3>Attributes</h3>{fields}"
                f"<h2>Update a payment</h2><p>{LONG.replace('Creates a new', 'Updates the')}</p>"
                f"<h3>Parameters</h3>{again}<p>{LONG.replace('Creates', 'Returns')}</p></main></body></html>")
        result = filter_document(page, input_format="html", article_body=True)
        self.assertEqual(result.text.count(FIELDS[4][1]), 2)


if __name__ == "__main__":
    unittest.main()
