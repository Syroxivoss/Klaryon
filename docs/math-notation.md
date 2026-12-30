# Keep mathematical notation in HTML

Use `--preserve-math` to read common mathematical structures in saved HTML. The option works with `combined` and `english`. It leaves plain text, Markdown and subtitles unchanged. The fixed baseline does not accept it.

## Try a fraction

Save this software example as `measurement.html`.

```html
<article>
  <p>The tray covers 6 m<sup>2</sup> of floor space.</p>
  <p>We measured <math><mfrac><mn>1</mn><mn>2</mn></mfrac></math> of the surface.</p>
  <p>Check the incomplete value <math><mfrac><mn>3</mn></mfrac></math> before publication.</p>
</article>
```

```sh
python -m klaryon filter measurement.html --preserve-math --out runs/measure
python -m klaryon preview measurement.html --preserve-math --out runs/measure.html
python -m klaryon verify runs/measure --source measurement.html
```

The first two paragraphs reach the clean file.

```text
The tray covers 6 m^(2) of floor space.

We measured (1)/(2) of the surface.
```

In the preview, choose **Review** to see the third paragraph. A fraction needs a denominator. The reader cannot infer a value from that markup. It sends the surrounding block and the available visible fragments to review as `unresolved_math`. Consult the original HTML to see the markup.

## How to read the output

| Structure | Example output |
| --- | --- |
| Fraction | `(1)/(2)` |
| Superscript and subscript | `x_(i)^(2)` |
| Square root | `sqrt(25)` |
| Indexed root, with the index first | `root(3, 27)` |
| Fenced arguments | `(a, b)`, `[1, 2)`, `{x}` |
| Limits of a large operator | `(∑)_(i = 1)^(n)` |
| Two rows with two cells each | `table(row((a), (b)), row((c), (d)))` |
| Ordinary HTML numeric scripts | `10^(−3)`, `H_(2)O` |
| Short symbolic index on a single variable | `A_(B2C)` |

The same option is available in Python as `filter_document(source, input_format="html", preserve_math=True)`. It adds `mathml`, `html_superscript`, `html_subscript` or `unresolved_math` to the evidence on affected blocks. Protected ranges follow the [usual character offsets](english-review.md). The reader never evaluates an expression.

- The MathML reader handles numbers, identifiers, operators, text, rows, simple style wrappers, fractions, roots and scripts. It reads the presentation branch of `semantics` once. It skips annotations, phantom elements and recognized hidden branches. It does not use alternate text, scripts, external resources or image contents.
- In ordinary HTML it checks adjacent plain `sub` and `sup` elements for short signed integers after likely bases. A short subscript on one letter may also contain a single letter or an uppercase identifier with digits. Simple `i` and `em` wrappers are supported. Linked references, ordinal suffixes and attributes on the script element prevent conversion. Unrecognized HTML scripts can still become ordinary text. Unmarked footnotes may look like powers.
- A document with a wholly or partly retained notation block skips near matching. The clean document can still match an exact duplicate. Entirely excluded equations do not disable comparison. The optional near audit uses `math_notation` for this skip.
- A repeated passage with mathematical notation may receive `math_repetition`. The option does not rescue navigation or corrupted text. Other structural checks still apply.

## Read grouped expressions

The HTML and [JATS](jats.md) readers share these rules for [MathML presentation markup](https://www.w3.org/TR/MathML3/chapter3.html).

- `mfenced` preserves common parentheses, brackets, braces and paired delimiters. The default is a comma between arguments. Supported separators are commas, semicolons and vertical bars. An explicit empty list adds no separator. A short list repeats its final character. One grouped argument keeps its internal operators.
- `munder` and `munderover` support simple lower and upper limits on sums, products, unions, intersections and integrals. Accents, unrecognized operators and missing arguments go to review.
- A rectangular `mtable` preserves row and cell order. Each cell appears in parentheses inside its row. A left brace with no closing delimiter is written as `left_brace(table(...))` only around a two-column table with at least two rows. The reader does not interpret the conditions.
- A single display cell used for alignment is unwrapped only when its table has `displaystyle="true"` and occupies the entire formula. Tables with merged cells, unequal row lengths, nested grids, explicit frames or rules, or more than 16 rows or columns go to review.
- A hidden value cannot fill a missing operand or cell. The reader can preserve the presentation of a complete equation without checking its mathematical correctness. Consult the source before relying on a result.

## Check formulas shown as images

Some saved pages provide an equation only as a picture. With `--preserve-math`, the HTML reader looks for explicit markers such as `<span class="inline-formula"><img class="inline-graphic"></span>` or an image marked with `role="math"`. It never fetches a URL, reads an image or guesses a value from an attribute. A single fallback image beside readable MathML in the same marked group and block does not raise a warning.

- Choose **Math images** in the preview when the file has affected text blocks. Each block shows the number of suspected images. The page also counts images without surrounding text. Open the original source to check what is missing.
- An affected block has the signal `math_image` and a `math_images` count in `audit.jsonl`. A number such as `(3)` left on its own goes to review as `math_image_label`. Ordinary prose can remain in the clean file with an incomplete expression. Two adjacent numbers separated by a recognized formula image receive a space. Affected paragraphs skip noise splitting.
- A picture with no surrounding text increments `standalone_math_images` on the input record. It creates no artificial text or review entry. A retained block with a possible formula image or an input with a standalone formula image prevents near matching. Exact deduplication still compares the resulting text.
- If there are warnings, `summary.json` includes `math_images`. The counts cover all inputs, including duplicates and empty results. `retained_blocks` counts affected blocks contributing any text to written documents. `written_documents` counts written inputs with at least one warning anywhere. The [report](report.md) lists up to six affected input positions.

The check is heuristic. An ordinary icon may use a math label. Unmarked images, hidden alternatives or complicated layouts can leave gaps undetected. A warning cannot establish the meaning or accuracy of a formula.

### Review only the affected sentences

Use `--review-math-sentences` when you want to keep the surrounding prose for inspection. It enables `--preserve-math` in `combined` and `english`. Choose one review policy per run. The filter rejects combining this option with `--review-math-images`.

Save this example as `survey.html`.

```html
<article>
  <p>The team measured the depth of the reservoir every morning. The last reading was <img role="math"> metres. A second team checked the records at the end of the week.</p>
</article>
```

```sh
python -m klaryon filter survey.html --review-math-sentences --out runs/survey
python -m klaryon verify runs/survey --source survey.html
python -m klaryon review runs/survey --reason math_image_sentence --out runs/survey-review.html
python -m klaryon preview survey.html --review-math-sentences --out runs/survey-preview.html
python -m klaryon report runs/survey --out runs/survey-report.html
```

The first and last sentences appear in the clean text, separated by a blank line. The middle sentence goes to review as `math_image_sentence`. Its offsets identify the available text in the extracted paragraph. They do not refer to the source HTML. Several images in one sentence produce one review row. A marked formula between two line breaks can belong to a single sentence.

- The reader tries to narrow a hold only in a paragraph that would otherwise be kept in full. It requires reliable positions for every gap. A boundary between sentences, ambiguous scientific abbreviations, contact masking, a change during text normalization or an existing partial decision can trigger whole-block review as `math_image_gap`. Existing drops and full reviews keep their original reasons.
- The reader tracks positions for up to 64 candidate images per block. It skips sentence selection in paragraphs longer than 32,768 characters, outside body, main or article regions, or with a link ratio of at least 0.35. Every remaining stretch of prose must contain at least six words. If nothing would remain, check the entire block.
- In `summary.json`, `math_sentences_for_review` counts individual sentences sent to review for this reason. It is included in `sentences_for_review`. Full blocks are counted separately. An affected paragraph may still contribute text to a written document and count toward `math_images.retained_blocks`.
- In Python, set `review_math_sentences=True` on `filter_document` or `run`. If you supply blocks directly, retain the `math_images` count and `math_image_offsets` from the HTML reader. A missing position list forces whole-block review.

Sentence boundaries are estimates. A nearby sentence may depend on the missing formula. Check the surrounding passage against the original before using it. Choose whole-block review below when that context is essential.

### Set aside incomplete blocks

Use `--review-math-images` when an incomplete calculation could change the meaning of a passage. It turns on `--preserve-math` and sends the entire affected block to review if any part would have entered the clean text. It works with `combined` and `english`. The ordinary setting still allows those passages through with a warning.

Save this example as `river.html`.

```html
<article>
  <p>The team read the river gauge twice a day throughout the summer.</p>
  <p>The new value is <img role="math" alt="equation"> metres above the old one.</p>
  <p>In July they completed <math><mfrac><mn>3</mn><mn>4</mn></mfrac></math> of the planned visits.</p>
</article>
```

```sh
python -m klaryon filter river.html --review-math-images --out runs/river
python -m klaryon verify runs/river --source river.html
python -m klaryon review runs/river --reason math_image_gap --out runs/river-review.html
python -m klaryon preview river.html --review-math-images --out runs/river-preview.html
python -m klaryon report runs/river --out runs/river-report.html
```

The first and last paragraphs stay in the clean text. The missing value sends the second paragraph to review as `math_image_gap`. Look up the expression in the original before reusing the passage. The review page only has the available masked text.

- Selection happens before this check. Existing drops and whole-block reviews keep their reasons. A partly retained block becomes one review row with no individual sentence offsets. Check the whole block, including any unrelated sentences it contains.
- The option leaves a standalone picture without text as a count only. Use the preview to locate affected documents. Inspect the originals before relying on any equations.
- Document matching, corpus audits and source checks operate on the resulting decisions. An input can become empty. A document containing only an affected paragraph contributes no clean text.
- In Python, use `review_math_images=True` with `filter_document` or `run`. For `filter_blocks`, supply blocks with the `math_images` count already set. The block interface has no access to the original HTML.

## Limits

This is a small presentation reader. A linear form can lose grouping, spacing, font distinctions or the meaning of adjacent variables. It does not parse TeX, render styles or implement all MathML. A custom fraction line thickness, unsupported construct, malformed expression or excessive size can send the block to review. The expression builder limits the open stack to 48 levels including the root, the number of visible child nodes to 2,048 and visible text to 32,768 characters. An empty element may have no visible fragments to save. Check scientific data against the source before using it.
