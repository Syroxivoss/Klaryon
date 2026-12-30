# Can Klaryon distinguish sentence order?

**The audit shows some preference for original prose over a random shuffle. It struggles when just two neighboring sentences change places.** We keep the feature observational. It never selects, edits or rearranges training text.

[Aggregate counts](coherence.json) · [Worked example](../docs/coherence.md) · [Scoring code](../klaryon/coherence.py) · [Evaluation code](../experiments/coherence.py)

## Paired comparisons

Each row compares the original paragraph with one alternative built from exactly the same sentences. A tie means the scores differed by at most 1e-12. An abstention means at least one score was unavailable. Every column counts paragraphs.

| Sample | Alternative | Original higher | Alternative higher | Tied | Abstained |
| --- | --- | ---: | ---: | ---: | ---: |
| Web, 130 | Random shuffle | 62 | 32 | 32 | 4 |
| Web, 130 | Reversed | 51 | 46 | 29 | 4 |
| Web, 130 | Interior swap | 43 | 56 | 27 | 4 |
| Books, 474 | Random shuffle | 200 | 155 | 112 | 7 |
| Books, 474 | Reversed | 225 | 134 | 108 | 7 |
| Books, 474 | Interior swap | 138 | 135 | 194 | 7 |

The web result varies with the comparison. Keeping both ends fixed and exchanging two neighboring interior sentences removes much of the advantage from detecting paragraph openings or conclusions. The alternative order won more often on this web test. In the books, the same comparison was almost even.

## What the extra signals contributed

For each method below, counts give original wins, alternative wins, ties and abstentions on the **same 130 randomized web comparisons**.

| Method | Original higher | Alternative higher | Tied | Abstained |
| --- | ---: | ---: | ---: | ---: |
| Mean neighboring word overlap | 56 | 39 | 35 | 0 |
| Directional links | 54 | 31 | 35 | 10 |
| Links plus first mentions and sentence openings | 62 | 32 | 32 | 4 |

The overlap control averages the intersection size divided by the union size for adjacent content-word sets. Reversing an entire paragraph preserves all those unordered pairs, so the overlap control tied on every reversal. That behavior provides a check on the experiment.

## Selection and limitations

We developed the rules on 52 eligible web paragraphs from 17 hosts. We fixed the code at `bcb823e` before evaluating the remaining hosts and the three books.

- **Web.** The [Scrapinghub fixture](https://github.com/scrapinghub/article-extraction-benchmark/tree/4a3bc979f76c0df73cb95fe272e2fc1b96f9f010) supplied 122 test pages across 85 hosts. Of 5,371 parsed paragraphs, 130 from 36 hosts qualified. We used paragraph blocks in body, article and main regions before filtering. The same host split has served earlier experiments.
- **Books.** [Pride and Prejudice](https://github.com/standardebooks/jane-austen_pride-and-prejudice/tree/91ffbebc833e7e4d06730afbb81a6024dc92e7cc), [The Time Machine](https://github.com/standardebooks/h-g-wells_the-time-machine/tree/fbd98543d4195ffdd8dbb90facb4309223bcb147) and [Walden](https://github.com/standardebooks/henry-david-thoreau_walden/tree/73623f64b08fbb42c5c5fee2a057f3e5e8b69dfa) supplied 2,752 section paragraphs. Of these, 474 qualified. Book-level counts vary. For random shuffles, the original won 51 comparisons and lost 52 in The Time Machine, compared with 83 wins and 45 losses in Walden.
- **Eligibility.** The common screen requires 4–12 distinct, complete sentences, at least three different words from a fixed English function-word list, no detected contacts or protected spans and bounded input length. We remove duplicate paragraphs within each evaluation after normalizing whitespace, case and Unicode. The screen excludes much short prose and dialogue.
- **Controls.** A deterministic seed from the normalized paragraph selects an adjacent interior pair and a shuffle distinct from the original, reversal and swap. All methods see the same alternatives. The JSON also reports a group-weighted result. It averages host or book means, assigning one point for a win, zero for a loss and half a point for a tie or abstention.

The original order is a proxy. Multiple orders may read well, and a web paragraph may already be broken. There are no human coherence labels in this comparison. Repeated vocabulary cannot establish truth, causality or training value.

## Separate pipeline check

We also passed the same 122 saved HTML pages through the file pipeline twice, with `--mode english --review-repeats` and exact document matching. Adding `--audit-coherence` left both `clean.jsonl` and `review.jsonl` byte-for-byte identical. All earlier audit decisions matched after removing the new measurements.

The audit scored 124 of 2,042 intact retained paragraphs. Of those 124, **92** had at least one adjacent swap with a higher score. Trying every neighbor creates many opportunities for a spurious improvement. This is another reason to avoid automatic edits. The runtime accepts up to 32 sentences and operates after structural checks. Its denominator differs from the paired experiment above.

## Reproduce

Run the following from a checkout. The preparation command and the explicit book fetch are the only network steps. Use `--archive PATH` for a local web archive and omit `--fetch` when the three book archives are cached. The [book loader](../experiments/book_order.py) verifies chapter digests before parsing.

```sh
python -m experiments.prepare
python -m experiments.coherence --split dev --save work/order-dev.json
python -m experiments.coherence --split test --save work/order-test.json
python -m experiments.book_order --fetch --save work/order-books.json
```

Choose new save paths. The outputs correspond to `dev`, `test` and `books` in the aggregate report. The book and web texts remain outside version control and the training pool.
