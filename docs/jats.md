# Read an article from JATS XML

A publisher may offer an [article in JATS](https://jats.nlm.nih.gov/archiving/tag-library/1.4/element/article.html) alongside HTML. In a saved XML file a formula can have a structured MathML representation even when the web page shows a picture. Klaryon can read one local XML article directly. The two input paths are independent. An HTML run never looks for an XML file and an XML run never looks for a web page.

## Try a local article

Save this invented example as `walk.nxml`.

```xml
<?xml version="1.0" encoding="UTF-8"?>
<article xmlns:m="http://www.w3.org/1998/Math/MathML">
  <front><article-meta>
    <title-group><article-title>The river walk</article-title></title-group>
    <abstract><p>The team mapped both sides of the old river trail.</p></abstract>
  </article-meta></front>
  <body>
    <sec>
      <title>Coverage</title>
      <p>They checked <inline-formula><m:math><m:mfrac><m:mn>5</m:mn><m:mn>8</m:mn></m:mfrac></m:math></inline-formula> of the route on foot.</p>
      <fig><caption><p>A map of the northern section.</p></caption></fig>
    </sec>
  </body>
  <back><ref-list><ref><mixed-citation>Regional maps, 1925.</mixed-citation></ref></ref-list></back>
</article>
```

```sh
python -m klaryon filter walk.nxml --out runs/walk
python -m klaryon preview walk.nxml --out runs/walk-preview.html
python -m klaryon report runs/walk --out runs/walk-report.html
python -m klaryon review runs/walk --out runs/walk-review.html
python -m klaryon verify runs/walk --source walk.nxml
```

The three clean blocks are

```text
The team mapped both sides of the old river trail.

Coverage

They checked (5)/(8) of the route on foot.
```

The title, figure caption and reference are in `review.jsonl`. The preview and review pages include text unless you use `--hide-text`. The report contains counts. Keep the original article, its attribution and any applicable license with the processed files. The reader does not check permissions.

## File formats and policy

Use `.xml`, `.nxml` or `.jats`, optionally followed by `.gz`. Each XML file needs a single `article` root with one direct `body`. Collections and arbitrary XML are unsupported. For multiple articles supply complete XML strings in the `jats` field of [JSONL or delimited records](extraction-noise.md). The three content fields `text`, `html` and `jats` are mutually exclusive. In Python use `filter_document(xml_string, input_format="jats")`.

- The primary abstract and body use the region `journal_body`. The reader keeps the order of supported headings, paragraphs, list entries, quotations, code and equations. A repeated heading or list entry can occupy a distinct position. The signal `journal_context` explains this exception to repeated-block filtering. Repeated prose still follows the normal rules.
- The region `journal` sends identified secondary text to review, including titles, captions, credits, reference entries, notes, supplements and available publication details. Check `journal_table` for table rows. Row excerpts can lose column alignment and merged cells. Keep the original XML for analysis of the data.
- An untyped section containing only labels, headings and supplementary files sends its heading to review as `article_attachment`. A section containing a paragraph, list or other primary material keeps its heading under the ordinary rules. The title's wording does not determine the result.
- The reader skips most front matter, including contributor lists and affiliations. Separate sub-articles and responses do not enter the main narrative. Unsupported extensions, empty containers and unrecognized structures can lose information. Never use the review file to reconstruct an article.
- Klaryon omits a subtree marked with `hidden`, `aria-hidden="true"` or a recognized inline style such as `display:none`. This applies to both primary and review text. A visible tail after a hidden element stays with its parent. A missing formula can still put the surrounding text in review. There is no stylesheet evaluation or rendering. Keep the input and generated files private.
- The XML reader interprets explicit scripts and [supported MathML](math-notation.md) automatically. It chooses a single representation from common [alternative formats](https://jats.nlm.nih.gov/archiving/tag-library/1.4/element/alternatives.html). It never executes TeX. Incomplete formulas can send surrounding text to review as `unresolved_math`. A formula with no readable material may have only a count. Check the source for missing values. The HTML options `--article-body` and `--preserve-math` are unnecessary for XML.
- A `jats` object in each XML audit record and the summary counts documents, primary abstracts, sections, figures, tables, supplements, references, formulas, unresolved formulas and skipped sub-articles or responses. Counts describe encountered structures before deduplication and include secondary material. They do not measure accuracy or certify that every structure was understood.

## What the parser accepts

Use UTF-8 XML 1.0. A publisher DOCTYPE may identify an external DTD. The reader never loads the DTD or resolves external resources. Internal subsets, entity declarations, undeclared named entities and malformed XML stop the run. Standard XML escapes and numeric character references work. The parser does not validate a JATS schema.

The [record size limit](extraction-noise.md) applies after decompression. Additional limits include 96 open elements, 150,000 elements per document, 128 attributes per element, 512 characters per namespace URI and 1,024 characters per expanded element name. Preserve the source and examine a sample of the results before relying on an unfamiliar publisher layout.
