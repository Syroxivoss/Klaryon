# Read the review queue offline

A review page lets you inspect uncertain passages and record human judgments. The filter has already excluded the displayed material. The page never puts words back into the output.

## Work through an example

Save this fictional report as `river.html`.

```html
<article>
  <h1>River survey</h1>
  <p>Every Friday, a volunteer team walks along the river to check water levels at each bridge.</p>
  <figure><figcaption>Water reached the third marker on Tuesday.</figcaption></figure>
  <p>The measurements help the team map the reach of each flood and plan their next visit.</p>
</article>
```

Use new output paths outside the source tree or under an ignored local directory.

```sh
python -m klaryon filter river.html --out runs/river --article-body
python -m klaryon review runs/river --out runs/river-review.html
```

Open `runs/river-review.html` in a browser. The title and caption appear in the list. The caption states a date missing from the two clean paragraphs. Mark it **Reconsider**. A person can now check the original report to decide whether the clean version needs the fact.

The page contains a local script and styles. It needs no server, network access or browser extension. JavaScript must be enabled for the controls.

## Make and save decisions

| Action | Meaning |
| --- | --- |
| **Keep excluded** or **1** | The passage looks unsuitable for this use. |
| **Reconsider** or **2** | The passage may contain useful details. Inspect the source. |
| **Check later** or **3** | More context is needed. This counts as a recorded decision. |
| **Clear decision** | Return the selected passage to pending. |
| **J** or **K** | Move to the next or previous passage in the current view. |

Use search, the rule filter and the decision filter to narrow the visible rows. Progress counts marked rows across this page. Turn off **Advance to next pending** to keep the current passage selected after a decision.

**Save decisions** requests a JSON download containing a page fingerprint, the ordered row numbers of the selection and any choices. Save before closing or refreshing the tab. The page keeps no decisions in browser storage. **Load decisions** accepts a file saved for the same verified run and the same ordered selection, including one made with excerpts hidden. A conflict cancels the entire import. Clear a conflicting choice before loading again.

## Find the source

**Review row** counts lines of `review.jsonl` from 1. **Input record** counts records in `audit.jsonl` from 1, including empty and duplicate documents. **Block** counts from 0 inside that document. Sentence ranges are half-open Unicode character offsets in the extracted, normalized and masked block. They do not refer to source markup or UTF-8 bytes. A repeated sentence may also point to its earlier copy.

## Limit what the page includes

```sh
python -m klaryon review runs/river --out runs/only-captions.html --reason article_caption
python -m klaryon review runs/river --out runs/first-page.html --limit 1 --hide-text
python -m klaryon review runs/river --out runs/second-page.html --start 2
```

- `--limit` accepts 1 to 500 rows. The default is 100. Excerpts show at most 2,400 characters per row. A notice identifies clipped text.
- `--reason` matches an exact rule name. `--start` is the first original review row to consider, including when filtering by rule. Use the returned `next_start` to continue with the same options. A null value ends the selection.
- `--hide-text` leaves the text out of the HTML source. The report still includes row positions, rule names, text lengths and a page fingerprint. The page omits document IDs and source paths in either mode.

The command requires a [verified run](verification.md) with stored checksums. It checks every review row against the audit before writing a new file, even for small selections. Encoded audit and review rows are limited to 128 MiB each. Keep the page outside the run directory.

## Summarize a queue across pages

Start with `python -m klaryon decisions runs/river` to see which rules sent passages to review. With no files supplied, all rows are pending.

After saving decisions from two pages, pass the paths to both files. Substitute the actual names of the saved files.

```sh
python -m klaryon decisions runs/river first.json second.json --examples 5
```

The command checks the run, page fingerprints and row numbers. It reads the whole queue, including passages outside the supplied pages. It leaves all files intact. Neither excerpts nor document IDs appear in the summary.

- `totals` counts each row once as `excluded`, `reconsider`, `later` or `pending`. Check later is a recorded decision. Pending includes unmarked rows and rows outside the supplied selections.
- `selected` counts distinct rows on the supplied pages. `recorded` counts distinct marked rows. Use `next_pending` with `review --start` to see the first unmarked row. A null value means every row has a decision.
- `by_reason` breaks down outcomes by rule. A single passage can have multiple reasons. `by_state` separates written documents from duplicates and empty documents.
- `--examples 5` lists up to five row locations for each of Reconsider and Check later. The range is 0 to 100. Add `--fail-on-reconsider` to get exit status 3 after a successful report with at least one Reconsider choice.

Repeated votes in overlapping pages count once. Different choices for the same row stop the report with exit status 1. To revise a decision, supply only the corrected export. A page fingerprint detects a mismatched selection or run. It does not authenticate a reviewer or the choices.

Decision files are limited to 128 KiB each. Older exports without an explicit selection can be matched when a whole page was marked or the default first page was used. For a partially marked older selection, generate a fresh page with the same rows, load the old decisions and save them again.

**Treat these files as private.** Contact masking is incomplete. Excerpts may still contain private information. Keep original inputs, outputs, review pages and decision files out of source control. Inspect the source before using any flagged passage.
