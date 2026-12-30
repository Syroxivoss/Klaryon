# Trace the order of a paragraph

The question is local. Given the **same sentences**, which order better fits a small set of English writing patterns? The audit leaves every filtering decision intact. The [evaluation](../reports/coherence.md) shows why automatic reordering would be risky.

## Try the example

```python
from klaryon import inspect_coherence

sentences = [
    "The library received a new collection of books.",
    "The books included a rare atlas of Japan.",
    "The atlas contained a map of Kyoto.",
    "The map showed the old roads through Kyoto.",
]
original = inspect_coherence(" ".join(sentences))
sentences[1], sentences[2] = sentences[2], sentences[1]
swapped = inspect_coherence(" ".join(sentences))

assert original.linked_neighbors == 3
assert swapped.linked_neighbors == 1
assert original.score > swapped.score
assert swapped.best_swap == (1, 2)
```

The first sentence introduces books. The second picks up those books and introduces an atlas. The third turns the atlas into a starting point for a map. Exchanging the middle sentences breaks two of the three direct links. The original scores about **0.818** and the altered order **0.227**. Indexing starts at zero.

## How the score works

[The inspector](../klaryon/coherence.py) extracts case-folded content words and discounts common function words. It uses two kinds of evidence.

1. **Links between neighbors.** Each shared term earns one point, with one additional point for each of three signals. The term moves from the last two content words to the first two, follows an indefinite article on the left, or follows a determiner such as “the” on the right. For a term in *k* sentences, divide each contribution by *k − 1*. This caps a term's total at four points across a paragraph.
2. **Order cues.** A repeated term used in different ways gets two points when the earliest mention looks like an introduction. The heuristic prefers “a map” before “map” before “the map”. A sentence beginning with a reference such as “these” earns two points for following another sentence. Selected sequence markers such as “first” and “finally” earn two points for fitting their expected position and sequence.

Divide the sum by four times the number of shared terms plus two times the number of order cues. The denominator is fixed for all permutations of a paragraph. The result is useful for comparing those permutations. It has no calibrated interpretation as a probability, a quality grade or an estimate of training value. A contradiction can share many terms with the preceding sentence.

## Reading a run

```sh
python -m klaryon filter data.jsonl --audit-coherence --out runs/order-audit
```

In `audit.jsonl`, look for `blocks[].coherence`. The pipeline checks whole retained paragraphs before document matching. It skips partial paragraphs because removed sentences create gaps.

| Field | Meaning |
| --- | --- |
| `status`, `score` | A scored paragraph has a value from 0 to 1. An abstention has a reason and a null value. |
| `sentences` | Detected sentence count, or zero when the check stops before splitting. |
| `shared_terms`, `linked_neighbors` | Terms occurring in multiple sentences and adjacent pairs sharing at least one term. |
| `order_cues` | Count of first-mention, reference and sequence cues. |
| `better_swaps`, `tied_swaps` | Results of trying each neighboring pair once, including both paragraph boundaries. |
| `best_swap` | Zero-based indices of the first highest-scoring improvement, or null. Use as a clue for inspection only. |

The inspector accepts a single paragraph with 4–32 distinct sentences, each at least two whitespace-separated parts long and ending with a period, question mark or exclamation mark. Size limits are 32,768 characters per paragraph and 4,096 per sentence. It skips recognized literals, contact markers and paragraphs without enough English function words. This language screen can miss English prose. With no repeated terms or order cues it returns `no_order_signal`.

The `coherence` section of `summary.json` reports paragraph counts, abstention reasons and the number of partial blocks skipped. Neither the text nor the extracted terms are written to the audit.
