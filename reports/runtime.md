# Local runtime checks

Use the first table to estimate which parts of a local run cost time. The second isolates matching when the same earlier documents are compared repeatedly. Both use one process at a time on the same Windows x64 machine with CPython 3.14.11. The machine was available for ordinary background work. All times are median elapsed seconds. The last column measures the reduction in median time.

## Filtering from JSONL to disk

Each trial reads 122 records from the [existing test split](../docs/evaluation.md) and writes a new run with exact deduplication. Text inputs use reference article bodies. HTML inputs use the corresponding original pages. Columns compare `9cdb925` with `69400da`. Those changes reduce repeated scans of diverse text and avoid some unnecessary pattern searches.

| Input and policy | Before | After | Less time |
| --- | ---: | ---: | ---: |
| Text, combined | 0.2818 | 0.2121 | 24.7% |
| Text, combined with near audit | 0.3727 | 0.2971 | 20.3% |
| Text, combined with corpus audit | 0.8764 | 0.7717 | 12.0% |
| Text, English, repeat and noise review, all five audits | 1.8877 | 1.7628 | 6.6% |
| HTML, combined | 1.7780 | 1.6722 | 5.9% |

Each case used eight pairs of runs in fresh Python processes. The order within pairs alternated. The clock covered `pipeline.run`, including input, scratch indexes, processing and output. It excluded interpreter startup, fixture verification, JSONL preparation and checks after writing. All 80 runs agreed within each case on the clean, review and audit file bytes and the summary values apart from elapsed time. The first HTML run took 8.04 seconds on the earlier version. It remains in the sample. Filesystem caches can affect these short timings.

## Candidate matching alone

Each scenario has 20 groups of 24 synthetic documents of 408 words each. A fixed seed varies the words in six copies of a short passage per group. We change one position in every variant, move the edit, move two edits, or shuffle all the words. The matcher uses an in-memory SQLite index with near matching and auditing enabled. Each trial includes index creation and close. It excludes document generation and result comparison.

| Scenario | Documents with a candidate | Before | After | Less time |
| --- | ---: | ---: | ---: | ---: |
| Shuffled words | 0 | 0.5439 | 0.4437 | 18.4% |
| One fixed edit position | 211 | 1.1671 | 0.5386 | 53.9% |
| One moving edit | 212 | 1.2011 | 0.5406 | 55.0% |
| Two moving edits | 213 | 1.1862 | 0.5343 | 55.0% |

These are six paired trials per scenario against `69400da`, alternating version order and rotating the scenarios. Every decision, earlier ID, reason and similarity matched. These synthetic groups stress reuse of the same candidates. The pinned text split had no natural qualifying near matches. Expect the benefit to vary with the input.

The matcher now computes a word fingerprint once per distinct word in a document. It reuses counts for previously seen candidates, evicting the least recently used entries to stay within 32,768 distinct four-word sequences summed over the cache. The byte cost depends on Python's object sizes. A candidate can be rejected early only if the maximum overlap still possible is below the existing threshold. [Read how candidates are accepted](../docs/near-matching.md).

## Compare HTML readers with the same extraction rules

```sh
python -B -m experiments.html_reader --repeats 8
```

This optional comparison uses the 59 development pages from the same verified fixture. It reads the HTML records once to prepare an input file. Each repetition runs the general and article policies twice, using a fresh directory with exact deduplication each time. It alternates the order of both policies and readers. With an even number of repetitions each reader goes first equally often.

The standard reader uses Python's built-in tag parsing and line tracking. The specialized reader handles a limited set of short lowercase tags with simple double-quoted attributes, and short closing tags. Tags needing character reference decoding, raw text containers and more complex syntax use the built-in parser. The internal reader skips source line tracking. Clean and review offsets come from the extracted text.

The experiment times the complete single-process filter, reporting elapsed and process CPU seconds separately. It compares the clean, review and audit files and all summary fields except elapsed time after each run. A mismatch stops the experiment. Use median wall time per reader and policy when comparing results. The measurement includes both tag handling and the change in line tracking. It cannot isolate their individual effects.

## Repeat the workloads

```sh
python -B -m experiments.matching_speed --repeats 6
python -B -m experiments.throughput --include-corpus --include-audits --repeats 8
```

The first command needs only the checkout. The second requires the verified local fixture in `work/scrapinghub`. The commands time the current revision, rotate scenarios within one process and print aggregate results. The extended throughput check compares all three JSONL files and summary values across repetitions. It includes additional HTML cases. For a paired comparison, use the same harness with each version of the package and alternate their order on a single machine. New processes and already warm ones can give different results.

These tests cover filtering and candidate comparison only. They establish no change in training quality, training time or resource costs.
