# Comparing equal amounts of text

Use `compare-budget` to ask how much of an independently prepared reference
survives when you take the same number of units from each output. It also
measures retention before sampling. Read both results together. A short
excerpt may match perfectly while missing most of the source.

This is a local text comparison. Training quality, factual accuracy, GPU time
and cost require separate measurements.

## Try four words at a time

Save the following line in `garden.jsonl` as UTF-8.

```json
{"id":"garden","reference":"Garden gates open daily","outputs":["Menu Garden gates open","Garden gates open daily"]}
```

```sh
python -m klaryon compare-budget garden.jsonl --unit words --block-size 4 --examples 1
```

The first output keeps three of the four reference words in order. The
second keeps all four. The two `ordered.per_1000` values are 750 and 1000,
so the second output has `ordered_vs_first.per_1000` of 250. Only the
second output matches a whole four-word window.

Add a second file called `weather.jsonl` with its own document ID.

```json
{"id":"weather","reference":"Rain stopped after lunch","outputs":["Rain stopped after lunch","Rain stopped"]}
```

```sh
python -m klaryon compare-budget garden.jsonl --unit words --block-size 4 --topic weather.jsonl --examples 2
```

One weather output has only two words. This document contributes no blocks
to either column. Its words still count in `untrimmed`. The report lists two
documents, one eligible document, one excluded topic and four sampled words
per output. You can see why the second output leads on the sampled text
but retains only six of the eight original words overall. The first keeps
seven.

## Using tokens

Save the following example in `tokens.jsonl`. The integers are illustrative
IDs in a single vocabulary.

```json
{"id":"sample","reference":[5,8,13,21,34,55,89,144],"outputs":[[5,8,13,21,12,12,12,12],[5,8,13,21,34,55,89,144]]}
```

```sh
python -m klaryon compare-budget tokens.jsonl --block-size 4 --rounds 10 --seed 81
```

For real measurements, prepare every output and the reference with the
same tokenizer, vocabulary, special-token policy and normalization. Record
those choices and the input order. Use comparable document boundaries.
Represent missing output by an empty array. Klaryon reads the IDs as given.
It does not load a tokenizer, open a model or contact a service.

## Counting documents

A few long documents can move the pooled mean. To see how often the result
holds, read `ordered_documents_vs_first` on each output in the total and in
each topic. Each document contributes to one row.

- `higher`, `equal` and `lower` compare the mean ordered matches per draw
  with the first column. Both outputs have the same sample size and number
  of draws on a document. The comparison uses exact sums before rounding.
- `excluded` means at least one output was shorter than one complete block.
  This row is separate from ties.
- Each row has a `documents` count split into `more_retained`,
  `same_retained` and `less_retained`. These compare ordered matches in
  the two full outputs, including any text outside the sampled blocks.

For example, use reference `[1,2,3,4,5]`, control `[1,2,3,4]` and second
output `[1,2,95,3,4,5]`. With four-unit blocks and two draws, either
alignment of the second output keeps three ordered matches. The control
keeps four. The full second output retains all five reference units, so
the document counts toward `lower.more_retained` in that column.

## Input and safeguards

- Supply one JSON object per UTF-8 line, optionally gzip-compressed with a
  `.gz` suffix. The only keys are `id`, `reference` and `outputs`. Use
  a nonblank string ID up to 256 characters, unique across all topic files.
- Supply a nonempty reference and two to eight outputs in the same column
  order for every row. The first output is the control. Empty outputs are
  allowed. Place independently selected reference material in its own field.
- The default `--unit tokens` expects arrays of integers from 0 through
  2147483647. For `--unit words`, supply strings and represent missing output
  with an empty string. Words are split at whitespace and normalized to NFC.
  Case and punctuation remain significant. Use tokens for text where
  whitespace does not reliably separate words.
- Each line is limited to 8 MiB after decompression. Each reference or
  output can contain up to 32768 units. The reader processes
  one document at a time and tracks digests of seen IDs for the whole run.
- The JSON report contains counts and numeric locations. `--examples N`
  shows up to the first N records across all files, including excluded
  documents. The default is zero and the maximum is 100. Topic and line
  numbers start at one. Keep the inputs and report private.

## Sampling and interpretation

1. Choose a block length between 4 and 32768 with `--block-size`. The
   default is 256. Each document contributes as many whole blocks as fit in
   its shortest output, equally across all columns. No block crosses a
   document. All rows count toward `untrimmed`, even if excluded from draws.
2. Choose 1 to 200 draws with `--rounds` and a seed from 0 through
   4294967295. Defaults are 100 and 4831. Draws alternate between aligning
   complete blocks to the start and end of each output. For zero-based
   document index `i` within a topic and draw `j`, each column uses
   `random.Random(seed + 1000*i + j).sample` on its block indices without
   replacement. Selected blocks stay in document order. Blocks in different
   columns can cover different passages. Record the Python version for
   reproducibility.
3. `ordered` counts the longest common subsequence of the sampled units
   and the full reference. Gaps are allowed. `matched_windows` counts
   consecutive runs of four units entirely within a selected block.
   A repeated run can match at most as many times as it occurs in that
   document's reference. Order and window matches are measured separately.
4. Rates use the total sampled units or available four-unit windows as
   the denominator. For each draw, `ordered_vs_first` and
   `matched_windows_vs_first` subtract the first
   column before aggregation. Minimum, mean and maximum are counts across
   draws. The per-1000 rate uses the mean. The range describes variation
   across draws on these files. It does not measure uncertainty across
   future sources or training runs.
5. Check `eligible_documents`, `short_documents`, `empty_documents`
   and the share of the full reference retained in
   `untrimmed.ordered_per_1000_reference`. Smaller blocks can include
   shorter documents and change the result. A zero denominator gives
   a JSON `null` rate.
6. Each `--topic FILE` adds a separate group. The top-level totals weight
   each sampled unit equally. `topics` shows the breakdown. In
   `equal_topic_weight`, the mean gives each group with eligible documents
   equal weight and reports how many groups were excluded.

A reference may omit valuable explanations or include unwanted material.
Inspect disagreements for lost numbers, qualifications, negation and code.
Use independent documents when evaluating a finalized filter.
