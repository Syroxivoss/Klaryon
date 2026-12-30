# Check similar documents before excluding any

Two versions of a schedule may differ by just a weekday. Klaryon can report the similarity and keep both versions. Start with the default exact policy and add `--audit-near`.

With [math notation](math-notation.md) enabled, a document with a retained or partly retained notation block also bypasses near matching. The exact comparison still applies. The audit counts this skip under `math_notation`.

## Documents containing code

If the written document includes a code block, the full document bypasses near matching. Its exact comparison preserves the spacing, indentation and Unicode spelling in the written text. It standardizes line endings to LF. For example, a line starting with one space and the same line starting with two spaces can have different meanings in a program.

The filter uses the structure of HTML and Markdown, including `pre` elements and fenced blocks. It keeps these documents in a separate group for exact matches. An otherwise identical document with no recognized code block can therefore survive alongside it. Code routed entirely to review does not change how the remaining prose is compared.

If you use `Deduplicator.check` or `Deduplicator.assess` directly, pass `has_code=True` for a document containing retained code blocks. Start a new index when changing the policy. Unmarked text still uses a conservative check for code-like punctuation. These rules operate after extraction and contact masking. Keep the source for tasks that require byte-exact original programs.

## Try a change of date

Save these two sample records in `revisions.jsonl`. The examples are for software testing only.

```jsonl
{"id":"one","text":"The museum opened a reading room beside the workshop where visitors can examine original maps and handwritten notes from the expeditions. The reading room opens every Monday. Each display includes a short explanation of the recording process and a description of the tools used in the field. A separate cabinet contains letters from the families that donated photographs to the town archive."}
{"id":"two","text":"The museum opened a reading room beside the workshop where visitors can examine original maps and handwritten notes from the expeditions. The reading room opens every Friday. Each display includes a short explanation of the recording process and a description of the tools used in the field. A separate cabinet contains letters from the families that donated photographs to the town archive."}
```

```sh
python -m klaryon filter revisions.jsonl --out runs/revisions --audit-near
```

Both IDs should appear in `clean.jsonl`. In the second row of `audit.jsonl`, check that `written` is true, `duplicate` is null and `near_candidate.of` is `one`. The reason is `word_change`. The review queue is empty. The audit records no passage or changed word. IDs still need to be private.

## Which decision is made?

| Policy | Exact repeat | Similar document |
| --- | --- | --- |
| `--dedup none` | Keep | Keep |
| `--dedup exact` | Exclude later copy | Keep |
| `--dedup near` | Exclude later copy | Exclude only a qualifying spelling or apostrophe variant |

The audit is independent of the chosen policy. It reports up to one earlier candidate per document. Exact repeats bypass the near check, even with `--dedup none`. When several candidates qualify, the first eligible spelling or apostrophe match wins. Otherwise the audit shows the highest verified overlap, preferring earlier arrivals on a tie.

| Reason | Evidence | Eligible for near exclusion |
| --- | --- | --- |
| `length_change` | Different word counts | No |
| `guarded_change` | Changed punctuation, layout, recognized number or protected context | No |
| `multiple_words` | Multiple word positions differ | No |
| `word_change` | One other word change, including changes in case | No |
| `internal_vowel` | One narrowly defined spelling difference | Yes |
| `apostrophe_style` | Matching words after normalizing internal curly apostrophes | Yes |

The spelling check permits a single missing vowel from `aeiou` between consonants in a lowercase ASCII word. Both forms must be 6–32 letters long with at least two letters unchanged at each end. For example, `windows` and `windws` may qualify. This is a heuristic. Real words can also differ in this way, and the first copy can contain the error. Use exact matching to retain both spellings.

## Coverage and limits

The [index](../klaryon/dedup.py) compares retained text after contact masking. For each eligible document, it selects eight anchors from overlapping four-word sequences. It considers up to four earlier IDs per anchor and verifies each candidate by counting common four-word sequences with multiplicity, divided by the larger sequence count. At least 90% overlap is required. Frequent anchors can hide matches. Matching is sensitive to order, and the search cannot identify an arbitrary paraphrase.

`summary.json` includes `near_audit.candidates`, counts by reason and `by_status`. Each input contributes once to the status counts. Empty output, exact repeats and code-like text bypass the comparison. The latter includes many URLs and mathematical symbols. Other skips cover more than 262,144 characters, word counts outside 50–8,192, and too few distinct sequence keys. An eligible document may have no prior candidate. Use fresh scratch storage for each run, split and index version.

## Controlled checks

The [comparison script](../experiments/near_matching.py) tests 16 substantive edits at three positions in both arrival orders. The earlier rule at `11a2f9a` excluded 80 of 96 revisions. The revised rule kept all 96. Both matched all six exact copies, six apostrophe variants and six internal vowel omissions. The revised rule retained 12 substitution or transposition examples that the earlier rule had excluded. The controls target known risks and reuse the same surrounding prose.

In a separate check on the [existing evaluation split](evaluation.md), 74 of 122 retained reference articles were eligible and 48 looked code-like. No natural near candidates appeared. We made two copies of each article, appended a different final sentence to each and used a fresh index per pair. All 74 eligible pairs reached the overlap threshold in each scenario.

| Change in the final sentence | Candidates | Excluded |
| --- | ---: | ---: |
| Monday to Friday | 74 | 0 |
| mW to MW | 74 | 0 |
| 41 to 42 | 74 | 0 |
| windows to windws | 74 | 71 |
| windows to windwos | 74 | 0 |

The last two rows show the cost of conservative matching. These fixed examples provide no estimate of natural duplicate prevalence, semantic equivalence or training gains.

```sh
python -B -m experiments.near_matching
python -B -m experiments.near_matching --web dev
python -B -m experiments.near_matching --web test
```

The first command uses only synthetic pairs. The last two require the verified fixture in `work/scrapinghub`. All three print aggregate results only.
