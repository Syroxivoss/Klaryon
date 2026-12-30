# Keep short values with their labels

A single HTML page can give several questions the same answer. It can also list different products or measurements with identical values. The combined and English modes use a few explicit relationships to preserve the short value after each distinct retained label.

```python
from klaryon import filter_document

html = "<dl><dt>Storage<dd>2 GB<dt>Memory<dd>2 GB</dl>"
result = filter_document(html, input_format="html")
assert result.text.split("\n\n") == ["Storage", "2 GB", "Memory", "2 GB"]
assert result.decisions[-1].reasons == ("paired_value",)
```

In the second entry the words are identical, but they describe memory. Removing the value would leave the last label without a measurement. When the same label and value recur together the ordinary duplicate check still applies.

## Relationships

- A term and its next description in a definition list, including an immediate grouping `div`.
- A question in a `summary` inside `details`, followed by an answer directly inside that container or in a paragraph or division. The question must end with a recognized question mark.
- A heading followed by a paragraph containing a simple measurement such as `24/7`, `2 GB` or `5 km/h` in the same container.

The value must immediately follow a fully retained label. Only short text without contact masks, links, literal spans or conflicting evidence qualifies. A value can also qualify when its only obstacle is a short fragment without context. The same text after an intervening block or an excluded label receives the usual checks.

The `paired_value` reason identifies decisions changed by this rule. The label is the preceding block. Inspect their positions with [preview](preview.md). Review of English sentences and repeated prose still applies. This check does not interpret units, reconcile contradictory answers or reconstruct missing data. It leaves plain text, the sequential control and matching across documents unchanged.
