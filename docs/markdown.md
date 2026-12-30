# Markdown from local HTML

Use the Markdown view when headings, list hierarchy, cell boundaries, source code or equations matter. One standard-library HTML pass provides both the filtered body and the layout. The reader never requests URLs, loads scripts or reads linked files.

## Local command

Run `python -m klaryon markdown saved.html --out clean.md`. Use a new path. The command accepts UTF-8 and UTF-8 with a byte order mark, including `.gz` input. Without `--out` it writes Markdown to standard output. An empty selection produces no text.

- The default policy selects the article body. Add `--general` to use general web selection on a reference sheet or documentation page.
- A supported article can carry its own top-level heading into Markdown. If a publisher credit separates a confirmed summary from the body, the summary can also bring back its immediately preceding, unique title in the same region. A question followed by a confirmed procedure can also identify an adjacent title above its section heading. A signed photo and verified writer card followed by body text can support a unique opening H1 even on a page without an article landmark. Use `--body-only` to exclude a title that the body selector sent to review. Ordinary retained headings still appear.
- A unique H2, H3 or H4 can serve as the article title when its visible text and the opening passage agree with the page metadata. Markdown preserves the original heading level. Look for `headline_and_lead` in the decisions.
- Contact masking stays enabled. The filter does not guarantee anonymization. Treat exported text, including code and equations, as private and untrusted.

## Python

```python
from klaryon import filter_markdown

source = "<main><h2>Sampling</h2><ol><li>Prepare</li><li>Measure</li></ol></main>"
document = filter_markdown(source)
print(document.markdown)
print(document.body.text)
```

`document.body` is the ordinary combined HTML result with math preservation. It includes the original decisions, masked text and missing formula image count. Use this field for ordinary body scoring. List numbers, code language labels and table separators are formatting and can change word-window scores when read as prose. `extract_markdown(source)` returns just the formatted string. Both functions support `article_body=False`, `include_title=False` and `mask_contacts=False`. Disabling masking can expose contacts.

The Markdown view has two explicit additions. It can show a reviewed, nonlinked article H1 with retained content in the same scope. It can also render a complete, explicitly delimited TeX expression that received only a short-fragment or symbol review. Neither addition changes the body decisions. These exceptions exclude navigation, peripherals, masked fragments and controls.

## Representation

- Preserve levels H1 through H6, nested quotes, bullets, ordered starts, explicit item values and reversed lists. Some Markdown readers renumber ordered items automatically. The source retains the recorded numbers. Nesting metadata is bounded to 16 levels.
- Keep a single occurrence of a merged table value. Reserve blank continuation cells and use an empty header for tables without headings. Represent line breaks in cells with `<br>`. A malformed, partially reviewed, oversized or unalignable grid falls back to selected text, without guessing cell coordinates. The grid budget is 128 columns, spans of up to 128 and 65,536 data slots. Row and column spans are represented by positions, not native Markdown merge instructions.
- Use adaptive backtick fences, preserve internal indentation in `pre`, and accept bounded `language-` or `lang-` class names on visible code. Outer newlines and line endings follow the ordinary reader. Inline literals use shorter fences where possible.
- Normalize visible inline TeX to dollar delimiters and standalone display equations to double-dollar fences. Convert supported presentation MathML into TeX, including fractions, indexed roots, scripts, large operators and matrices. Hidden nodes, scripts, image text and alternative annotations never supply expressions. Unsupported, incomplete or masked structures cannot reconstruct missing notation. Source whitespace inside ordinary paragraphs follows the HTML reader.
- Keep visible link labels without destinations. Output is intended as training text. It is not an HTML sanitizer or a safe TeX execution environment. If displaying exported text, use a renderer with raw HTML, network access, external resources and unsafe math extensions disabled.

## Regression measurement

Run `python -m unittest tests.test_markdown tests.test_news_flow` to check the bilingual unit tests. They construct small inputs in memory. No saved pages are required.

For a separate measurement, run `python experiments/structure.py --fixtures PATH` with a local folder of matching files such as `tables.en.html` and `tables.en.md`. Use lowercase topic names and two- or three-letter language codes. The command compares the complete Markdown and measures ordered full-line overlap using a longest common subsequence. Indentation and blank lines matter. An empty or incomplete folder raises an error. Keep data and expected output in an ignored location such as `work/`. A perfect formatting score alone cannot establish performance on unseen web pages.
