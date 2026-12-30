# Parallel filtering

Use extra local processes when one file contains many independent documents, especially HTML pages. Start with two or four and time a representative sample. Small inputs and workloads dominated by corpus audits may finish faster with the default of one process. A single text, Markdown or HTML file has only one document.

```sh
python -m klaryon filter pages.jsonl.gz --article-body --workers 4 --out runs/pages
python -m klaryon verify runs/pages --source pages.jsonl.gz
```

Choose an integer from 1 to 32. Each worker starts a fresh Python interpreter and takes additional memory. The parent reads and validates the input, updates the shared document history in order and writes the outputs. The worker pool only receives the document format, content and filtering options. Document IDs and source grouping keys stay in the parent. Two-pass source review reuses the same pool.

Changing the worker count on the same Python build preserves document order, first occurrences, source checksums and the bytes of all three JSONL files. The summary records the filtering policy and elapsed time. The worker count is an execution choice and is omitted. Source verification replays with one process. An input error or a stopped worker aborts the run. Retry with one process to diagnose failures and reduce memory usage.

## Resource limits

- Each batch includes up to 32 rows totaling up to 65,536 content characters. A longer document forms its own batch.
- The queue holds at most two batches per worker and at most 8,388,608 input characters across submitted batches.
- A document longer than 1,048,576 characters runs in the parent after earlier batches drain.
- These limits apply to input text in flight. Interpreter memory, decoded objects, parsing, returned results and indexes also consume memory. The usual 16 MiB per-record input limit still applies after decompression.

## Calling from a Python script

Save the following as a file, with process creation protected by the main guard. For an interactive shell or notebook, use the default of one process or run the CLI as a separate command.

```python
from pathlib import Path
from klaryon.pipeline import run

if __name__ == "__main__":
    report = run(Path("pages.jsonl.gz"), Path("runs/parallel"), workers=4, article_body=True)
    print(report["written"])
```

## Comparing local throughput

From a source checkout with the pinned fixture already prepared locally, run

```sh
python -m experiments.throughput --data work/scrapinghub --repeats 3 --compare-workers 4
```

The comparison times each policy with one process and with the requested worker count, including process startup and shutdown. It adds a separate HTML article-body case and checks output digests and stable summaries across paired runs. Add `--include-corpus --include-audits` to include additional indexing and audit costs. Use the same computer, interpreter and input when comparing timings. The results describe these workloads only.
