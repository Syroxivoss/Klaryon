# Reviewing repeated sentences

To inspect repetitions in local English prose, use `--review-repeats`. Add `--mode english` if you also want grammar review. Document matching runs later and has its own `--dedup` setting. The default leaves sentence repetition review off.

```sh
python -m klaryon filter data.jsonl --out runs/repeat-review --review-repeats
```

## Trace one decision

```python
from klaryon import filter_document

first = "We do not plan to open the archive on Fridays."
changed = "We do plan to open the archive on Fridays."
copy = "We don’t plan to open the archive on Fridays."
paragraph = f"{first} {changed} {copy}"

result = filter_document(paragraph, review_repeats=True)
decision, = result.decisions
span, = decision.review_spans
assert span.rules == ("sentence_variant",)
assert paragraph[span.source_start:span.source_end] == first
assert paragraph[span.start:span.end] == copy
assert result.text == f"{first} {changed}"
```

The first two sentences disagree. Both survive because the second removes a negation. The last sentence uses a contraction and goes to review. A human reader still needs to resolve the contradiction.

## What the code compares

[The detector](../klaryon/repetition.py) uses the same [sentence boundaries](../klaryon/sentences.py) as English grammar review. It considers sentences with at least eight word tokens and at most 4,096 characters. Each candidate is compared with up to eight preceding sentence positions in the same paragraph. Short sentences still consume positions. A new match refreshes the window and keeps the original source offsets.

- `sentence_copy` records an exact match in the normalized, masked block.
- `sentence_variant` allows whitespace changes, curly apostrophes, selected sentence-initial capitals, optional commas after three introductory phrases and a small set of negative contractions.
- Word order, numbers, signs, units, interior capitalization and other punctuation stay significant. Recognized inline literals, quotations, URLs and contact placeholders make a sentence ineligible. Grammar review takes priority, so a sentence already sent to review cannot supply a match.

[The structural pass](../klaryon/quality.py) normally discards paragraphs dominated by repeated phrases. With this option, a paragraph rejected for a loop can recover if removing copies leaves acceptable prose. The residual text must pass the combined structural rules. Other exclusions still apply, including the fixed baseline's repetition rule. A short refrain can still trigger structural filtering.

## When every reading is different

Consider a paragraph made of eight sentences like “The monitoring station recorded a daily maximum temperature of 18 degrees during the morning inspection.” Each sentence gives a different value. The structural pass sees a loop. Removing exact copies cannot help because each measurement is unique.

With `--review-repeats`, a paragraph that still fails the loop check can go to review as a whole. The original masked paragraph stays together even when a duplicate occurs alongside different values.

- `protected_loop` indicates a recognized quote, URL or other protected literal. An unresolved double quote or backtick also qualifies.
- `masked_loop` indicates a masked contact. Two different contacts can look identical after masking.
- `varying_loop` indicates a small difference within a recurring sentence pattern. Two nearby sentences must share at least eight unchanged whitespace-separated parts containing words, with at least four distinct words. The check allows two substitutions, or one changed span of up to two parts when the lengths differ. It uses the same eight-position window, normalization rules and length limit as sentence review.
- `numeric_loop` covers recurring numeric records that remain unresolved. A sentence and two of its eight nearest predecessors must have digits in the same whitespace-separated field positions. The other fields must match after case folding and supply at least four distinct alphabetic words. Each entry can be at most 4,096 characters. Equal readings can represent separate observations.

For example, consider “The temperature is 12 degrees.” followed by the same short statement with several other readings. If the sequence repeats enough for the structural pass to reject the paragraph, the numeric pattern can send the entire paragraph to review. It never selects a copy to remove. An ordinary retained paragraph continues through the usual checks.

An abbreviation can end a record. Both the variation and numeric checks also consider that possible boundary for whole-block review only. They never use an uncertain split to identify a removable copy.

These are reasons to inspect a passage. The wording could reflect a correction, a different unit, a negation or a typo. A whole-block review leaves clean text unchanged and has no sentence offsets. The summary counts it under `reasons` and `blocks_before_dedup`. Very short records and changes distributed across many fields can still be missed.

## Inspect the output

For sentence matches, `review.jsonl` contains the later occurrence. Both review and audit carry the half-open ranges `start` / `end` and `source_start` / `source_end` within the same normalized, masked block. The audit omits the sentence text. The summary separates `repeat_rules` from `english_rules`. Counts precede document matching.

Intentional refrains, lists written as prose and literary repetition deserve manual review. The detector has no semantic model and cannot identify arbitrary paraphrases. Read the [evaluation report](../reports/sentence-repetition.md) before enabling this on a corpus.
