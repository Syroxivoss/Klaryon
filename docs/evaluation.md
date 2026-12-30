# Evaluation protocol

## Scope

This protocol tests extraction of article bodies from saved multilingual HTML. It does not measure grammar, factual accuracy, the usefulness of an English pretraining mixture or the cost of training a model. There is no model in this experiment.

## Reproduce

From the project root, use Python 3.11 or newer. Preparation is the only network step. It downloads the pinned benchmark archive, verifies the contents, and saves a small allowlist under `work/scrapinghub`. No external extractor code is run.

```sh
python -m experiments.prepare
python -m experiments.compare --split dev --save work/dev.json
python -m experiments.compare --split test --save work/test.json
```

To work offline, pass a local ZIP to `python -m experiments.prepare --archive PATH`. Omit `--save` to print summary metrics only. A save path must be new.

The [Scrapinghub dataset](https://github.com/scrapinghub/article-extraction-benchmark/tree/4a3bc979f76c0df73cb95fe272e2fc1b96f9f010) contains 181 saved pages with reference article bodies. Published page rights remain with their owners. The repository includes neither HTML nor reference passages. Source data must never enter the training or tokenizer pool.

## Freeze the protocol before scoring

1. Lowercase the hostname using Python's URL parser, remove a leading `www.`, and compute SHA-256 of the hostname. Place a host in development when the integer digest modulo three equals zero. Put all remaining hosts in the test set. This groups exact hosts rather than registrable domains. Related publishers and syndicated stories can still cross groups.
2. Use only the development set to adjust policies. In development we observed unrelated cards after article text. We added a contiguous prose span for pages with multiple dense paragraphs and retained neighboring structured blocks. Freeze extraction and decision rules before measuring test results.
3. Feed only HTML to both paths. Reuse the same parser, contact masking and signals. Baseline applies fixed exclusions sequentially. Combined interprets multiple pieces of evidence and can divert ambiguous blocks to review. Both discard repeated blocks in the same document. Do not run corpus-level deduplication on this benchmark.
4. Re-score the archived Trafilatura 2.0.0 output as an external point of comparison. It receives no Klaryon postprocessing. The cached predictions provide no runtime measurements. This is a different pipeline, not a controlled ablation.

## Word boundaries in the filter

Structural checks count words on NFC text before folding case. For example, the uppercase dotted I in `İstanbul` becomes two code points after folding. Matching the word first keeps that name as one word. The fixed and combined policies use the same count. They can classify a short sentence differently from an older build that split the name. Keep the original version with each run.

This check uses a regular expression. Languages that write many words without spaces or use combining marks that remain separate after normalization can still have inaccurate counts. The benchmark scoring procedure below stays independent of these decisions.

## Scoring

Follow the [upstream protocol](https://github.com/scrapinghub/article-extraction-benchmark/blob/4a3bc979f76c0df73cb95fe272e2fc1b96f9f010/evaluate.py) using an independent implementation. Compare case-sensitive four-word windows, including multiplicities. For inputs shorter than four words, compare the entire nonempty token sequence as one unit.

- **Precision** averages the matched fraction of predicted windows across nonempty predictions.
- **Recall** averages the matched fraction of reference windows across nonempty references.
- **F1** is the harmonic mean of those two averages, scaled to 0–100 for display. It is not the average of the page F1 scores.
- **Wins and losses** compare the two policies' F1 page by page. The JSON report also provides a separate mean paired page difference with a 95% descriptive bootstrap interval, resampling whole hosts 2,000 times with seed 4831. This interval is not for the headline F1.
- **Timing** includes parsing through final text assembly. It excludes reading, decompression, scoring, corpus deduplication and output writes.

Run the two policies on a separately annotated English corpus before drawing conclusions about English data selection. Any changes informed by this test set require a fresh evaluation set for a new holdout claim.
