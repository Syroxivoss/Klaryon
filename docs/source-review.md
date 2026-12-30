# Source-specific review and output comparisons

A newsletter prompt can appear at the end of many otherwise useful documents. Klaryon can collect evidence across one file before deciding whether to put a repeated prompt into the review queue. Both the option and the separate comparison tool are local.

## Three articles from one source

Save this software example as `grouped.jsonl`.

```jsonl
{"id":"a","source":"publisher-01","text":"Researchers catalogued the entire collection of rare books.\n\nFor more stories, subscribe to our newsletter today."}
{"id":"b","source":"publisher-01","text":"The railway museum reopened its east wing on Friday.\n\nFor more stories, subscribe to our newsletter today."}
{"id":"c","source":"publisher-01","text":"A film crew restored a nineteenth-century camera.\n\nFor more stories, subscribe to our newsletter today."}
```

```sh
python -m klaryon filter grouped.jsonl --out runs/original
python -m klaryon filter grouped.jsonl --review-boilerplate --out runs/candidate
```

Expect the three opening paragraphs in `clean.jsonl`. The recurring final paragraph should appear three times in `review.jsonl` with reason `source_boilerplate`. A second publisher would have to qualify independently.

## How the evidence works

- Supply an opaque `source` string of at most 256 characters in JSONL, NDJSON, CSV or TSV. The reader ignores missing or invalid keys for this check. It never infers a publisher from the document ID. A single text or HTML file has no source group.
- The first pass applies the requested filtering options and counts distinct retained prose documents per source. Case and whitespace differences alone cannot multiply support. Even a single-paragraph document contributes to the denominator if it has prose.
- Only a whole first or last prose paragraph can qualify, and the document must have at least two retained prose paragraphs. The entire paragraph must match one of a small set of English prompts such as `Please join our mailing list.` Extra details, conditions, numbers, masked contacts and quoted examples are ineligible. A prompt followed by a sentence about opening hours stays intact. This deliberately misses some real promotions.
- An identical normalized prompt at the same edge must occur in at least three distinct documents and at least 60% of that source's distinct prose documents. These are initial heuristics. First and last positions accumulate support separately. An eligible copy contributes once even when a quoted copy with identical wording appears first.
- The second pass reviews matches in every eligible record, including the first occurrence. It protects a document if all its prose would move to review. The check happens before document matching. A digest check aborts publication if the sequence of parsed records changes between passes.

Both passes reread and filter the input. The SQLite tables in the local scratch directory hold fingerprints and counts. Source keys are omitted from output metadata. Keep inputs, review text and scratch storage private. A frequent statement can be useful even if it matches a known pattern. Inspect the queue. Use separate files per training, validation and evaluation split.

## Find losses between runs

With Node.js installed, run the following optional checks. The Python filter has no Node dependency.

```sh
node tests/test_compare_runs.mjs
node experiments/compare_runs.mjs runs/original runs/candidate
node experiments/compare_runs.mjs --context runs/original runs/candidate
node experiments/compare_runs.mjs --context --trace-review runs/original runs/candidate
```

The tool streams both audit files and the corresponding retained documents in order. It requires matching document IDs and order. Use exactly the same source data. Matching IDs alone cannot prove identical input content. The report counts changed, newly retained and missing documents, distinguishes normalization-only differences, and shows at most 20 flagged one-based audit row positions without IDs or excerpts.

`number_loss` and `negation_loss` mean a distinct number or recognized English marker present in the first retained text disappeared in the second. Each field counts documents. The flags can overlap. For example, deleting a page counter can remove a number legitimately, while moving a negation elsewhere in the same passage can change meaning undetected. Treat each flag as a reason to inspect the corresponding input. These counters do not estimate accuracy or training value.

### Check repeated values and nearby words

Add `--context` to catch changes that leave the same number or English negation somewhere in a document. In the three-article example both comparisons report three modified documents and zero warnings. Removing the newsletter prompt preserves all the markers.

| Original | Candidate | Additional warning in `context` |
| --- | --- | --- |
| We had 42 samples. We tested 42. | We had 42 samples. | `number_count_loss` |
| No signal. No response. | No signal. | `negation_count_loss` |
| Output was 5 mW. | Output was 5 MW. | `number_context_change` |
| Do not open. Close. | Open. Do not close. | `negation_context_change` |

The extra check looks at documents written in both runs. If a marker disappears completely, the ordinary loss flag applies. If fewer copies remain, the count warning applies. Otherwise the tool compares how often each combination of nearby words and symbols occurs, up to two tokens on either side. It stops at common sentence punctuation, treats `5kg` and `5 kg` alike and preserves unit case. A new occurrence alone triggers no warning.

The overall `flagged` count includes each affected document once. `context.additional_flagged` counts rows flagged only by the extra check. Each sampled row has a `details` list of categories. Values and their neighboring words stay in memory for one document. The report omits both. Local punctuation changes can trigger a warning, and changes farther away can escape detection. Check the corresponding records in both `clean.jsonl` files and the candidate's `review.jsonl` to learn what moved.

### Account for removals

Add `--trace-review` to check whether the review queue explains the differences. In the three-article example, expect `review_trace.checked` and `review_trace.explained` to equal 3. The three newsletter prompts account for all removals, so `explained_entries` is 3 and `unresolved` is 0.

This option reads both review streams alongside the audits. It verifies IDs, block positions, reasons and sentence ranges, including Unicode character lengths. A missing, extra or misaligned review record stops the comparison. Use it only with complete runs.

Each modified or disappeared document contributes once to `checked`. New documents and differences limited to whitespace or NFC normalization are counted separately in the main report.

- `explained` counts documents whose previous clean text becomes the candidate clean text after removing all newly reviewed entries in order. Matching uses complete, non-overlapping passages at whitespace boundaries. Occurrences already in the previous queue are subtracted by normalized text and count. `explained_entries` sums the new entries in these matches.
- `additions_only` means every original whitespace-separated part still appears in order, with extra parts in the candidate. An insertion can still change meaning.
- `unresolved` covers all other changes, including edits, filtering without review, or a mixture of additions and removals. `unresolved_rows` lists up to 20 one-based audit positions. Start manual checks there.

The tool tries matching from both ends to handle repeated sentences. If neither pass succeeds, a bounded search checks whether retained words and whole review entries can be interleaved in their original order. Large ambiguous cases can still remain unresolved. An exact match shows that the text is accounted for after normalization. It cannot establish why the filter moved it or whether the decision was appropriate. Tracing never suppresses a warning.
