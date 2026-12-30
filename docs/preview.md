# Preview one local document

Use `preview` to inspect the decisions on one saved page without creating a corpus run. The page shows the extracted text after parsing and contact masking, including dropped blocks. It never loads the original website or runs its scripts.

Save the following software example as `example.html`.

```html
<nav>Open menu</nav>
<main>
  <h1>Library hours</h1>
  <p>The library opens at noon. She often go home. We close at six.</p>
  <p>Write to desk@example.org for the reading list.</p>
</main>
<footer>Cookie preferences</footer>
```

```sh
python -m klaryon preview example.html --mode english --out preview.html
python -m klaryon preview example.html --mode english --hide-text --out counts.html
```

Open the first output locally. Choose **Partial** to see the paragraph with an agreement warning. Only the middle sentence is highlighted. The opening time and the closing time remain in the clean text, separated by a blank line. The contact placeholder replaces the email address. **Dropped** shows the menu and footer. Reset the filters to see all blocks again.

- Search the extracted blocks by text, type or rule name. Filters affect only the block list. The clean pane always represents the full result. Monospace helps check indentation.
- Expand a reason to see its rule names and evidence. Block indices start at zero, as in the audit. Sentence positions are half-open Unicode character ranges in the masked block. Earlier positions locate the first occurrence of a repeated sentence. Subtitle cue numbers start at one.
- The second output omits document text from the HTML itself. It retains counts, labels and positions. Neither output includes the input path, document ID or source key as metadata. Those values may still occur in visible text. Keep both files private.

## Keep an English warning in place

```sh
python -m klaryon preview example.html --audit-english --out warnings.html
```

Choose **With warnings**. The count is the number of affected blocks. Purple underlines locate retained sentences. Orange highlights identify sentences moved to review, for example when using `--review-repeats`. **Find in clean text** takes you to the first warning in the selected block. With `--hide-text`, expand a reason to see the positions without excerpts. [Compare English review and warnings](english-review.md).

## Select a record in a larger file

```sh
python -m klaryon preview pages.jsonl.gz --record 7 --article-body --out page-7.html
```

Record numbers start at one. The reader skips table headers and blank record lines and stops after the requested record. It does not validate later records. A missing record or an invalid earlier row stops the preview. Each invocation requires a new HTML output path.

Use the same document options as in the intended run. The default is `combined`. Try `--article-body` on editorial HTML, `--review-repeats` for repeated sentences, `--review-noise` for extraction problems or `--wrapped-prose` for plain text with soft wraps. Use `--mode english` only on known English prose.

A preview shows the output of `filter_document`. Cross-document deduplication and source-specific review happen only during a full run. A short preview cannot establish the quality of a corpus. For a completed run, see the [text-free report](report.md) and [review queue](review.md).
