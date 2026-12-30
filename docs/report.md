# Inspect a completed run

The `report` command builds a local HTML snapshot and prints a JSON summary. It needs a completed run with stored checksums. Choose a fresh page path outside the run. Neither the source file nor a network connection is needed.

## Try a small example

Save these four lines as `notes.jsonl`.

```jsonl
{"id":"a","text":"The team recorded river levels on both sides of the bridge throughout the winter."}
{"id":"b","text":"The team recorded river levels on both sides of the bridge throughout the winter."}
{"id":"c","html":"<aside><p>A separate team kept records near the lake every morning.</p></aside>"}
{"id":"d","html":"<nav>Return to the main menu</nav>"}
```

```sh
python -m klaryon filter notes.jsonl --out runs/notes
python -m klaryon report runs/notes --out runs/overview.html
```

Open `runs/overview.html` locally. The first document reached the clean file. The second matched it exactly. The third has one review row. The fourth has no surviving text or review row. Its input position is 4. Input positions count parsed records from 1, so a table header and skipped blank lines do not count.

If the run used [English warnings](english-review.md), the report also shows how many retained sentences were flagged and up to six input record numbers. Use each number with `preview --audit-english --record` on the original input and repeat the document options. The preview shows the individual document before cross-document checks.

## Add review decisions

```sh
python -m klaryon review runs/notes --out runs/check.html
```

Open the [review page](review.md), mark the first row **Reconsider** and save the choices as `choices.json`. Keep that file private. Run the next command where you saved it, adjusting the paths as needed.

```sh
python -m klaryon report runs/notes --out runs/updated.html --decisions choices.json
```

The new snapshot lists row 1 under **Reconsider**. For a larger queue, supply multiple files after `--decisions`. Agreement on a row counts once. Conflicting choices or a page for another run stop the command before writing a report. Use the first unmarked row with `review --start`. The page shows up to six positions per follow-up list. [The decisions command](review.md#summarize-a-queue-across-pages) can show more. No decision edits the clean file.

## What the checks cover

- The command checks stored file digests, matches clean and review rows to the audit in input order and checks that duplicate references point to an earlier written document. It uses a temporary SQLite index of hashed IDs and written status. Keep temporary storage private.
- The report recomputes block, reason, character, mask, review and document counts. Blocks are counted before document deduplication. One block may yield several review rows, including in a duplicate document. Groups use a primary reason per dropped block or review row.
- The HTML and JSON omit document text, IDs, paths and file digests. Counts, choices and positions can still reveal information. The offline page uses no JavaScript or external resources.
- Matching counts and IDs cannot establish whether the extraction was correct, whether a duplicate was justified or whether a run was deliberately rewritten. To compare with the source, [replay the saved policy](verification.md). To check quality, inspect samples against references.
