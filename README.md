# Klaryon

```text
    <div>%&#@<!--             /\
    #<a>&</a>%<td> ~~~~~~    /  \     ______________________
    <span>&#<p>%&# ~~~~~~~  /    \    ______________________
    <!--%<b>&#</li ~~~~~~  /  <>  \   ______________________
    &#<td>%</a>-->        /________\

                       K  L  A  R  Y  O  N
                  clean text from the noisy web
```

**Turn saved web pages into clean text and Markdown for language model training.** Klaryon keeps the main text, separates likely menus and advertising, and records a reason for each decision. You can inspect excluded passages before building a corpus.

**Research preview v0.2.0** · Python 3.11+ · CPU only · Standard library · [Apache-2.0](LICENSE)

Use a local HTML file from a checkout. No model download or network access is required.

```console
python -m klaryon markdown saved.html --out clean.md
python -m klaryon filter saved.html --article-body --out runs/article-body
```

The first command writes Markdown. The second creates a new run directory with the retained text and review records. Keep these local. They can contain sensitive passages.

[Quick start](#quick-start) · [Example](docs/walkthrough.md) · [Blind results](#blind-evaluation-v010) · [Development results](#article-extraction-results) · [Markdown](docs/markdown.md) · [Python API](#python-api) · [Limits](#limits)

## Blind evaluation on WebMainBench (v0.2.0)

Klaryon v0.2.0 was frozen and tagged before this measurement, then run once
on 5,809 pages from 4,049 websites it had never seen: the sealed part of
[WebMainBench](https://huggingface.co/datasets/opendatalab/WebMainBench)
(OpenDataLab, Apache-2.0). Before any development, the 7,809 pages were split
by website with a fixed seed; every website of our earlier development sets
went to the development part, and the remaining websites were sealed. The
sealed pages were not opened until this run, and the set is now retired.
Each tool got one attempt per page with the HTML only; 48% of the pages
contain tables and 16% are not in English.

**Klaryon had the highest F1 of the four tools. It is tied with
rs-trafilatura (the difference is not statistically significant) and
significantly ahead of go-trafilatura and trafilatura.** Against
rs-trafilatura, Klaryon is significantly ahead on precision and on F0.5 and
significantly behind on recall: it keeps less boilerplate and somewhat less
of the main text.

| All 5,809 pages | Precision | Recall | F1 (95% interval, websites) |
| --- | ---: | ---: | ---: |
| **Klaryon v0.2.0** | **80.86** | 81.76 | **81.31** (80.5–82.2) |
| rs-trafilatura | 78.39 | **83.70** | 80.96 (80.1–81.8) |
| go-trafilatura | 80.45 | 78.39 | 79.41 (78.4–80.5) |
| trafilatura | 80.56 | 73.14 | 76.67 (75.5–77.9) |

| Klaryon minus | Precision | Recall | F1 | F0.5 |
| --- | ---: | ---: | ---: | ---: |
| rs-trafilatura | **+2.48** (+1.7 to +3.3) | −1.94 (−2.8 to −1.1) | +0.35 (−0.4 to +1.1), tied | **+1.65** (+0.9 to +2.4) |
| go-trafilatura | +0.41 (−0.3 to +1.2), tied | **+3.36** (+2.5 to +4.3) | **+1.90** (+1.2 to +2.7) | **+1.01** (+0.4 to +1.7) |
| trafilatura | +0.31 (−0.4 to +1.1), tied | **+8.61** (+7.5 to +9.8) | **+4.64** (+3.8 to +5.5) | **+2.08** (+1.3 to +2.9) |

Bold differences are significant (the 95% website interval excludes zero);
the F1 row against rs-trafilatura is the primary result.

F1 by group, with the F1 difference to rs-trafilatura (95% website intervals):

| Group | Pages | Klaryon | rs-trafilatura | go-trafilatura | trafilatura | Klaryon minus rs-trafilatura |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| Conversational style | 512 | 71.38 | 66.37 | **71.92** | 66.84 | **+5.00** (+2.6 to +7.3), significantly ahead |
| English | 4,866 | **81.61** | 80.93 | 79.17 | 76.37 | +0.69 (−0.1 to +1.5), tied |
| Pages with tables | 2,786 | **78.87** | 78.03 | 77.28 | 73.61 | +0.84 (−0.3 to +1.9), tied |
| Not English | 943 | 79.73 | **81.04** | 80.61 | 78.09 | −1.31 (−3.7 to +1.4), tied |

On conversational pages Klaryon and go-trafilatura are tied (−0.55, −3.1 to
+2.0). Pages not in English are Klaryon's weakest group: it trails both
rs-trafilatura and go-trafilatura there, though neither difference is
significant.

<details>
<summary>How the WebMainBench run was done</summary>

The split protocol was written before the dataset was split, and a second
protocol for this run was written and hashed (SHA-256 `abb85bc7…6647f82`)
after Klaryon was frozen at commit 99805fb, tag v0.2.0, and before the sealed
file was read. The script checked the file, page count and page-identifier
digests against the seal before scoring. The reference is the visible text of
each page's `main_html`; tokens are word characters, with every Han and kana
character a token of its own; scores use four-token windows with page-averaged
precision and recall and their harmonic mean. One attempt per page, no
network, no retries; empty outputs stay in the sample (trafilatura returned
nothing for 11 pages, the others for none). The primary result and the
four-tool ranking use 1,000 bootstrap resamples of whole websites (seed
20261231); page intervals (seed 20261230) were also pre-registered and lead to
the same conclusions for the primary result. F0.5 and the website intervals of
the group results were added after the run and were not pre-registered.
Klaryon was developed on the other 2,000 WebMainBench pages from 1,396
websites, and on its own earlier development sets; no page or website of the
sealed part was used.

</details>

## Outside check on the DAnIEL corpus (v0.2.0)

The same frozen code, Klaryon v0.2.0 (tag v0.2.0), was then measured on the
re-annotated DAnIEL corpus (Lejeune and Zhu, 2018, "A New Proposal for
Evaluating Web Page Cleaning Tools", *Computación y Sistemas*), as distributed
in the [waddle](https://github.com/rundimeco/waddle) repository (commit
be875ce, GPL-3.0). Klaryon was never developed or tuned on this corpus. It is
an outside check, not a blind test: **no protocol was written or hashed
before this run**, and the corpus is public.

DAnIEL contains **only news articles**, collected from 2011 to 2012, in
English, Chinese, Polish, Greek and Russian. Of its 2,089 listed pages, the
1,689 that have both an HTML file and a reference text were used, from 469
news websites. It has no Turkish or Japanese pages.

**Klaryon had the highest F1 of the four tools and is significantly ahead of
all three.**

| 1,689 news pages | Precision | Recall | F1 |
| --- | ---: | ---: | ---: |
| **Klaryon v0.2.0** | **80.40** | 81.83 | **81.11** |
| go-trafilatura | 76.17 | 81.94 | 78.95 |
| trafilatura | 76.23 | 81.30 | 78.68 |
| rs-trafilatura | 74.59 | **82.39** | 78.30 |

F1 by language, with Klaryon's F1 minus each tool's (95% website intervals;
bold means the interval excludes zero, the others are tied):

| Language | Pages (websites) | Klaryon | rs-trafilatura | go-trafilatura | trafilatura | Klaryon minus rs / go / trafilatura |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| All | 1,689 (469) | **81.11** | 78.30 | 78.95 | 78.68 | **+2.81** (+1.1 to +4.7) / **+2.16** (+0.1 to +4.1) / **+2.42** (+0.3 to +4.7) |
| English | 475 (210) | **81.73** | 79.51 | 80.19 | 80.00 | **+2.22** (+0.8 to +3.8) / +1.54 (−0.0 to +3.4), tied / **+1.73** (+0.0 to +3.9) |
| Chinese | 401 (91) | 84.18 | 77.71 | **85.02** | 83.34 | **+6.46** (+1.0 to +12.2) / −0.84 (−4.2 to +2.3), tied / +0.83 (−3.6 to +5.2), tied |
| Polish | 274 (43) | **81.33** | 79.33 | 74.07 | 74.38 | +2.00 (−0.4 to +4.4), tied / **+7.25** (+3.1 to +13.4) / **+6.94** (+3.0 to +13.5) |
| Greek | 273 (18) | 84.21 | **84.81** | 81.20 | 81.04 | −0.60 (−4.7 to +3.2), tied / +3.01 (−5.8 to +11.2), tied / +3.17 (−5.4 to +11.6), tied |
| Russian | 266 (110) | **71.43** | 68.26 | 70.09 | 71.15 | +3.16 (−2.1 to +8.3), tied / +1.33 (−2.5 to +4.6), tied / +0.27 (−3.6 to +4.3), tied |

Two lower bounds round to zero: against go-trafilatura in English the bound is
−0.01 (tied), and against trafilatura in English it is +0.04 (ahead).

<details>
<summary>How the DAnIEL run was done</summary>

The tools, versions and scoring are those of the WebMainBench run above: the
reference is the corpus's own reference text of each page, tokens are word
characters with every Han and kana character a token of its own, and scores
use four-token windows with page-averaged precision and recall and their
harmonic mean. Each tool got one attempt per page with the HTML only; no
output was empty. Intervals use 1,000 bootstrap resamples of whole websites
(the website is read from the file name; seed 20270103); page intervals were
also computed and are narrower. Because nothing was registered in advance,
these numbers are reported as an outside check only. One unreleased variant of
Klaryon (a change to the density test for Chinese and Japanese text) was also
measured on this corpus; it was not adopted on the strength of this result.
The corpus pages and references are not part of this repository.

</details>

## Blind evaluation (v0.1.0)

Klaryon v0.1.0 was frozen and tagged before this measurement, then run once
on 236 pages from 228 websites it had never seen: the sealed reserve of the
WCXB web content extraction benchmark
dev split (Murrough Foley, 2026, CC BY 4.0), with every domain of our development
sets excluded. The pages were not opened before or after the run, and the set
is now retired. All 33 methods got one attempt per page with the HTML only.

**Klaryon ranked second of 33, 0.19 F1 points behind rs-trafilatura. The
difference is not statistically significant.** Klaryon had the highest
precision of the top three and was significantly ahead of go-trafilatura and
trafilatura.

rs-trafilatura and the WCXB benchmark share an author; independent benchmarks
are recommended for comparison.

| All 236 pages | Precision | Recall | F1 |
| --- | ---: | ---: | ---: |
| rs-trafilatura | 88.66 (85.5–91.3) | 87.62 (84.3–90.7) | **88.14** (85.2–90.6) |
| **Klaryon article mode** | **89.04** (86.3–91.5) | 86.88 (83.9–90.1) | 87.95 (85.4–90.5) |
| go-trafilatura | 87.00 (84.1–89.7) | 83.71 (80.4–87.3) | 85.32 (82.4–88.0) |
| trafilatura 2.0.0 | 84.70 (81.5–88.0) | 77.57 (73.2–81.8) | 80.98 (77.3–84.3) |

| F1 difference, Klaryon minus | 95% interval (pages) | 95% interval (websites) |
| --- | ---: | ---: |
| rs-trafilatura | −2.2 to +1.9 | −2.2 to +2.0 |
| go-trafilatura | +0.5 to +4.7 | +0.5 to +4.8 |
| trafilatura | +4.2 to +9.7 | +4.3 to +9.9 |

F1 by page type (95% intervals):

| Type | Pages | Klaryon | rs-trafilatura | go-trafilatura | trafilatura |
| --- | ---: | ---: | ---: | ---: | ---: |
| Article | 151 | 94.63 (92.7–96.0) | 94.80 (92.4–96.6) | 94.26 (92.5–95.8) | 92.35 (89.8–94.5) |
| Service | 51 | 81.79 (76.2–86.8) | 83.81 (76.8–89.6) | 76.15 (69.8–81.9) | 66.28 (58.3–74.1) |
| Forum | 16 | 62.47 (45.7–77.7) | 56.50 (42.6–71.2) | 60.53 (47.1–74.9) | 44.06 (29.1–56.4) |
| Listing | 13 | 69.22 (49.9–86.0) | 65.04 (49.0–78.6) | 51.22 (31.3–70.9) | 52.35 (31.6–71.9) |
| Collection | 3 | 71.22 (12.3–100) | 88.32 (64.9–100) | 53.68 (15.1–91.5) | 53.28 (15.1–88.9) |
| Product | 2 | 60.16 (7.2–86.5) | 54.01 (7.2–83.6) | 62.35 (7.1–93.3) | 46.65 (0.0–93.3) |

Forum, listing, collection and product have too few pages for any
conclusion; their intervals are very wide. The sample follows the natural mix
of the source, so articles dominate the overall score.

<details>
<summary>How the blind run was done</summary>

The protocol was written before the sample was opened: Klaryon commit
4d670b8, tag v0.1.0, tests on Python 3.11 and 3.14, a rehearsal of the whole
pipeline on development pages, a lock file written before reading, digest
checks on every page and reference, no network, and no change to the
extractor, sample or scorer afterwards. Timeouts, crashes and empty outputs
stay in the sample; Klaryon had none. Scores use the same four-word-window
scorer as below (page-averaged precision and recall, harmonic mean).
Intervals are 2.5th and 97.5th percentiles of 1,000 bootstrap resamples of
pages (seed 20261230); difference intervals are paired, and the website
intervals resample whole websites (seed 20261231). Only per-page counts were
stored. An earlier blind run of a previous version on a different sample
(535 pages, 507 websites) also placed Klaryon second, 1.7 points behind
rs-trafilatura.

</details>

## Article extraction results

This is a **development benchmark** on 385 saved pages from 367 hostnames.
We used these pages to improve the extractor. The scores measure how well
the output matches the reference article text. They do not measure model
quality, training cost or accuracy on unseen websites.

| Policy | Precision | Recall | F1 | Exact word matches | Empty outputs |
| --- | ---: | ---: | ---: | ---: | ---: |
| Simple filter | 86.86 | 86.19 | 86.52 | 19 | 2 |
| **Klaryon article mode** | **95.93** | **96.86** | **96.39** | **134** | **1** |
| Difference in points | +9.07 | +10.68 | +9.87 | | |
| 95% interval for the difference | +7.47 to +10.84 | +9.13 to +12.48 | +8.58 to +11.40 | | |

Article mode improved F1 on 342 pages, tied on 30 and scored lower on 13.
The development sample is mostly English. No page in this set was
identified as Turkish. The English and Turkish unit tests check formatting
and specific failure cases separately.

<details>
<summary>How the scores were computed</summary>

Both policies processed the same HTML with contact masking enabled.
Precision is the share of returned four-word sequences found in the
reference. Recall is the share of reference sequences recovered. Matching
respects case and repetition. A shorter nonempty text supplies one sequence.
We average precision over nonempty predictions and recall over all pages.
F1 is the harmonic mean of those two averages. Exact matches compare
the entire word sequence. Differences use unrounded numbers.

| 95% intervals on the 0–100 scale | Precision | Recall | F1 |
| --- | ---: | ---: | ---: |
| Simple filter | 85.02–88.64 | 84.15–87.90 | 84.99–87.94 |
| Article mode | 94.89–96.90 | 95.72–97.83 | 95.57–97.13 |

We used 1,000 paired bootstrap resamples of the 385 pages with replacement,
seed 20261230 and the 2.5th and 97.5th percentiles. The interval on the
difference uses paired results in each resample. These intervals reflect
sampling variation within this development set.
See the [scorer](klaryon/benchmark.py) and [paired comparison](docs/paired_metrics.md).

The [earlier study on 122 pages](reports/article-extraction.md) used a
different sample and an earlier version. Its results are reported separately.
No benchmark pages, reference texts or per-page results are shipped.

</details>

For saved articles, try `--article-body` to route likely captions, title blocks and previews to review. It can also recover prose separated by a box of related links or enclosed in a site-wide form. Plain text is unchanged. [Inspect a short example and the safeguards](docs/article-body.md).

Short values can recur under different labels. Klaryon recognizes adjacent definition entries, explicit questions with short answers and headings with measurements. [See when a repeated value stays in the text](docs/paired-values.md).

For scientific HTML, add `--preserve-math` to keep fractions, powers, roots and subscripts legible. If an equation exists only as an image, choose `--review-math-images` to set aside the whole block or `--review-math-sentences` to keep surrounding prose when possible. [Check notation and incomplete equations](docs/math-notation.md). If the publisher supplies a [JATS file](docs/jats.md), pass it directly to the filter. The journal reader uses structural sections and reads simple MathML automatically.

## Clean Markdown

Run `python -m klaryon markdown saved.html --out clean.md` for a local page. The [Markdown guide](docs/markdown.md) covers preserved headings, nested lists, tables, code indentation, TeX and supported MathML. In Python, `filter_markdown(html)` returns both `.body` with the ordinary filtering decisions and `.markdown` with the formatted output.

## Inputs and review

Klaryon reads local text, Markdown, HTML, [JATS XML](docs/jats.md), [SRT and WebVTT](docs/subtitles.md), JSONL, NDJSON, CSV and TSV files, including gzip-compressed inputs. Run `python -m klaryon --version` to identify your build or [create a portable archive](docs/portable.md). The [training pilot](docs/training-pilot.md) describes a separate way to test model quality.

## Blind passage review

[Compare the three filtering policies](docs/samples.md) with a private questionnaire. Read a random sample of masked passages without seeing the decisions. Optionally inspect more passages where the filters disagree. Klaryon keeps the two groups separate when scoring your answers. For a fixed number of random passages per topic, add each extra file with `--topic FILE`.

## Equal-size comparisons

[Compare outputs at the same token count](docs/compare-budget.md) with `compare-budget`. Supply reference text and the outputs of two to eight policies as token IDs or words. The report shows how much original material fits in each sample, how much remains in the full outputs and which documents were too short to contribute. Use `--topic FILE` to see whether long documents from one subject dominate the result.

## English sentence review

Use `--audit-english` to flag sentences **without removing them**. Add it to `filter` or `preview` on known English prose. Open the preview, choose **With warnings**, then **Find in clean text** to read the sentence in context.

The optional `english` mode isolates suspicious sentences and keeps the rest of each paragraph. In the original evaluation of 754 held-out English learner sentences, the language rules flagged **18 of 153** sentences in the two lowest expert grades and **3 of 240** in the highest grade. The current version adds checks for short opening clauses. Coverage is limited. The default remains `combined`.

[Trace a sentence through the code](docs/english-review.md) · [Inspect the evaluation and exclusions](reports/english-review.md)

## Repeated sentences

Add `--review-repeats` to keep the first usable copy of a sentence and send later occurrences to review. If the structural filter rejects a series of similar statements, the entire paragraph can go to review. This includes repeated numeric records with shared wording. In a controlled test this option restored **785 of 873** web paragraphs with an inserted copy. It produced no sentence matches on the 122 unmodified test pages.

[See what counts as a repeat](docs/sentence-repetition.md) · [Check the controls and misses](reports/sentence-repetition.md)

## Sentence order audit

Use `--audit-coherence` to compare the order of an intact English paragraph with nearby alternatives. The audit adds measurements to `audit.jsonl` and `summary.json`. It leaves the clean text and review queue unchanged. In the web test, the score favored the original over a random shuffle in 62 of 130 comparisons and favored the shuffle in 32. A smaller change, swapping two interior sentences, often fooled it.

[Trace a paragraph](docs/coherence.md) · [Read the paired comparisons](reports/coherence.md)

## Document and corpus audits

`--audit-information` highlights nearby sentences that repeat wording, change a detail or add a clause. It also counts explicit examples, reasons, conditions, definitions and measurements. These are clues for a reader. The filter never discards text on their strength.

[Inspect one pair and see the limits of the comparison](docs/information.md)

`--audit-density` measures repeated three-word sequences, local vocabulary diversity and compressibility in each document. `--audit-corpus` compares vocabulary, five-word sequences and complete sentences across written documents. It gives the positions of the longest shared sentence in both clean records. Both options leave selection unchanged.

[Compare five documents and interpret the audit](docs/corpus-audit.md)

After filtering two splits independently, run `python -m klaryon overlap runs/first runs/second`. It reports shared documents and complete sentences, with optional row locations. Add `--passage-words 16` to find long shared passages inside different sentences. Use `--originals first.jsonl second.jsonl` to check for full copies before filtering, even when IDs differ. With `--source-groups first.jsonl second.jsonl`, it also checks for publishers in both original files. [Try a two-file example](docs/overlap.md).

## Similar documents

Use `--audit-near` to locate small revisions without changing which documents are kept. Check high-overlap pairs before enabling `--dedup near`. Replacing a weekday, a measurement unit or a single word can change the meaning of an otherwise identical page. The default remains exact matching.

[Inspect a pair and read the controls](docs/near-matching.md) · [Check local runtime measurements](reports/runtime.md)

## Extraction noise

`--review-noise` separates page labels, subtitle timecodes, short navigation menus, link lists, spaced lettering and some encoding defects from neighboring prose. Look at the review queue before using the output. Detection is deliberately optional.

For transcripts with soft line breaks, add `--wrapped-prose`. It preserves prefixes such as `2021.` or `- 5` that can resemble Markdown. On the same 3,666 controlled menu and page label insertions, recovery improved from 3,654 to 3,666. Four of 122 unmodified reference articles changed when switching layouts. Use the default layout for real Markdown.

[Input formats and examples](docs/extraction-noise.md) · [Recovery study and limitations](reports/noise-recovery.md)

## Recurring prompts and preservation checks

`--review-boilerplate` looks for short calls to action repeated at the same edge of distinct documents from one explicit source group. It uses two passes and sends matches to review.

The optional comparison tool checks two runs for lost documents, number changes and missing English negations. Use `--context` to flag fewer occurrences and changes to nearby words or units. Add `--trace-review` to check which removals the review queue explains.

[Review recurring prompts and compare runs](docs/source-review.md) · [Try the optional Rust counters](docs/native-windows.md)

## Quick start

Inspect one local document with `python -m klaryon preview article.html --out preview.html`. The page shows what was kept, sent to review or dropped. [Try the example and see the privacy options](docs/preview.md).

From a checkout, run the command below with a local file. No installation is required.

```sh
python -m klaryon filter article.html --out runs/article
```

For a corpus, supply one UTF-8 JSON object per line. Use a unique string ID and exactly one of `html`, `text` or `jats`. Additional metadata is ignored except for the optional `source` grouping key. Choose opaque IDs without personal information.

```json
{"id":"doc-001","html":"<nav>Menu</nav><article><h2>Methods</h2><p>Each sample was weighed before the next reading.</p></article>"}
{"id":"doc-002","text":"The same scale was used for every measurement."}
```

```sh
python -m klaryon filter data.jsonl --out runs/combined --dedup exact
python -m klaryon filter data.jsonl --out runs/control --mode baseline --dedup exact
python -m klaryon filter data.jsonl --out runs/warnings --audit-english
python -m klaryon filter data.jsonl --out runs/english --mode english --dedup exact
python -m klaryon filter data.jsonl --out runs/repeats --review-repeats
python -m klaryon filter data.jsonl --out runs/order --audit-coherence
python -m klaryon filter data.jsonl --out runs/corpus --audit-density --audit-corpus
python -m klaryon filter excerpts.csv.gz --out runs/excerpts --review-noise
python -m klaryon filter grouped.jsonl --out runs/grouped --review-boilerplate
```

Each invocation requires a new directory. The program stages output locally, rejects malformed records, and never edits the input. On Windows, if a reader briefly blocks the final folder move, Klaryon retries that move up to five times. The delays total at most 310 ms. It stops if the destination appears. Each single file document, JSON line or logical table row can be up to 16 MiB after decompression. The two example records above are format examples only. The source review option uses a separate, optional `source` string in tabular and JSONL records.

For a file with many independent HTML records, try `--workers 4`. The default is one process. Extra workers use more memory and can slow down small files. [Compare throughput and verify identical results](docs/workers.md).

| Output | Purpose |
| --- | --- |
| `clean.jsonl` | Accepted text and its document ID, one object per surviving document. |
| `review.jsonl` | Uncertain blocks or sentences, their positions and reasons. Excluded from clean output. |
| `audit.jsonl` | Structural signals, actions, reasons, duplicate references and optional near-match, order, density and corpus diagnostics, without block text. |
| `summary.json` | Document counts, masks, block decisions, duplicate counts, elapsed time and integrity checksums. |

Check a completed run with `python -m klaryon verify runs/article`. Supply `--source article.html` to repeat the saved policy in temporary storage and compare the results. [See what verification covers](docs/verification.md).

To inspect held passages locally, run `python -m klaryon review runs/article --out runs/inspection.html`. Open the new file in a browser to search by reason, inspect positions and save individual decisions. The page includes private excerpts unless you add `--hide-text`. [Try an example and check the privacy limits](docs/review.md).

Run `python -m klaryon decisions runs/article` for a breakdown of the review queue. Append one or more saved decision files to count choices, locate pending rows and [check for conflicting decisions](docs/review.md#summarize-a-queue-across-pages).

Use `python -m klaryon report runs/article --out runs/overview.html` to check that the three output files agree and see which inputs produced no text. The page contains counts and row numbers. [Add saved choices to the overview](docs/report.md).

## How the filter works

1. **Extract.** Parse HTML locally without executing scripts. Preserve paragraphs, headings, lists, quotations, code and tables. Plain text supports common Markdown boundaries.
2. **Observe.** Detect link density, repeated phrases, broken characters, interface text and a few English agreement patterns. Mask common email addresses and recognizable IPv4 and IPv6 literals.
3. **Decide.** The baseline applies fixed exclusions in order. The combined policy considers the block type and the surrounding run of prose. It can keep a short heading, quarantine an ambiguous fragment or exclude repeated navigation.
4. **Review sentences.** Optionally isolate English language warnings and repeated sentences. The audit links each repeated sentence to its source in the paragraph.
5. **Deduplicate.** The default removes exact matches after text normalization. Documents with retained code blocks use an exact check that preserves spacing and skips near matching. Use `--dedup none` to disable document matching, or `--dedup near` to add conservative four-word overlap checks for prose. The first accepted copy wins. Matching uses a temporary SQLite index on disk.

## Python API

```python
from pathlib import Path
from klaryon import filter_document

page = Path("article.html").read_text(encoding="utf-8")
result = filter_document(page, input_format="html")
for decision in result.decisions:
    print(decision.action, decision.block.kind, decision.reasons)
```

Use `result.text` for retained text, including retained portions of paragraphs. Pass `mode="english"` to enable sentence review for English prose. For streamed processing and document-level matching, use `klaryon.pipeline.run` or the command line.

## Limits

- Structural heuristics cannot establish factual accuracy, educational value or training efficiency. English grammar hints are narrow. They can flag valid dialogue or dialect.
- The parser does not render JavaScript, external CSS or image text. Long mixed pages can have multiple useful sections outside the selected article span.
- Near matching is approximate. New numbers, negations and longer changes receive extra protection, but meaningful small differences can still be lost. Review a sample before scaling.
- [Contact masking is partial](docs/contact-masking.md). Treat all inputs, local outputs and IDs as sensitive. Only use material appropriate for your intended purpose. Keep corpora and model weights out of version control.

## Development

```sh
python -m unittest discover -s tests -v
```

The tests run offline. Test fixtures are not training examples. Keep experiments in separate output directories to avoid mixing sources, policies or splits.

## License

Klaryon is licensed under the [Apache License, Version 2.0](LICENSE). The license covers the software. Third-party content and datasets have their own terms. Check them before processing or redistributing any material.

## Provenance

`python -m klaryon about` prints the Klaryon mark, the version and a
fingerprint: a SHA-256 digest over the package's own source files, independent
of line endings and install location. Two copies with the same fingerprint run
the same rules, so a fingerprint published with a release shows whether a copy
is unmodified. The [NOTICE](NOTICE) file carries the attribution that the
Apache License, Version 2.0 asks every redistribution and derivative work to keep.
