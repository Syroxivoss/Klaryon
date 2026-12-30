# English sentence review

**The language rules flagged 18 of 153 sentences in the lowest two expert grades.** They missed 135. They also flagged 3 of 240 sentences in the highest grade. The current implementation is an optional review tool with narrow coverage. The default policy remains `combined`.

[Aggregate counts](english-review.json) · [Evaluator](../experiments/english.py) · [Code walkthrough](../docs/english-review.md)

## What the language rules caught

We used the [ETS GUG annotations](https://github.com/EducationalTestingService/gug-data/tree/5f2c5c023a20fdc18ecc3e2630bb0d71898e4277) described by [Heilman et al. (2014), section 2](https://aclanthology.org/P14-2029/). We grouped learner sentences by the single expert judgment. Grades 1 and 2 cover incomprehensible and somewhat comprehensible sentences. Grade 3 covers comprehensible sentences that can contain errors. Grade 4 is the highest grammaticality rating. We excluded Other/Incomplete and used no crowd scores.

| Language check on the 754 test rows | Grades 1–2 (153) | Grade 3 (361) | Grade 4 (240) | Total flagged |
| --- | ---: | ---: | ---: | ---: |
| Previous paragraph-start agreement hint | 0 | 0 | 0 | 0 |
| Sentence rules without the joint surface check | 13 | 14 | 2 | 29 |
| Sentence rules with the joint surface check | 18 | 20 | 3 | 41 |

Each cell counts sentences once, even when several rules fire. The joint check requires evidence from at least two of case, punctuation and spelling. It added **five** lower-grade warnings alongside **one** additional highest-grade warning. In all, the rules flagged 4 of 16 grade-1 sentences and 14 of 137 grade-2 sentences.

These are warning rates by expert grade. A warning need not locate the problem that influenced a rating. A spelling or punctuation warning can occur in a grammatical sentence. The lowest-grade group is small, and learner writing differs from general web prose.

## What left the clean output

After scoring the language rules, we also passed each test row through `filter_document` as its own plain-text document. This diagnostic includes standard contact masking and structural decisions. It has no cross-document matching or neighboring paragraphs.

| Policy | Grades 1–2 empty | Grade 3 empty | Grade 4 empty | Total empty |
| --- | ---: | ---: | ---: | ---: |
| Default `combined` | 0 | 1 | 2 | 3 |
| Optional `english` | 18 | 21 | 5 | 44 |

The two additional grade-4 exclusions came from `isolated_fragment` in both policies. This rule sends short fragments without terminal punctuation or supporting context to review. Both policies also excluded one grade-3 row for repetition (`loop`). All 41 language warnings in this run sent complete rows to review. No test row had partially retained text. Multi-sentence paragraphs can behave differently.

## Protocol and reproduction

Development used 747 scored rows. The sentence rules flagged 22 of 149 lower-grade, 14 of 358 grade-3 and 0 of 240 grade-4 rows there. We froze the rules at `785f49e` before evaluating the test split. No exact matches crossed splits after Unicode NFKC normalization, case folding and whitespace collapse. This check cannot detect paraphrases. Use a fresh holdout for changes informed by these results.

The [source dataset](https://github.com/EducationalTestingService/gug-data) is available under [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/). We used it only for evaluation. This repository contains aggregate counts and no source sentences from the dataset.

```sh
python -m experiments.english --fetch --split dev --save work/english-dev.json
python -m experiments.english --split test --save work/english-test.json
```

The first command requests the pinned TSV only if missing. Both commands verify its SHA-256 digest. For offline use, supply a previously downloaded file via `--data PATH`. Choose new save paths. Compare the outputs to the `development` and `test` objects in the aggregate report. The `modes` objects measure language checks alone. The `pipeline` objects count empty and partially retained documents.

This experiment does not measure factual accuracy, training quality or compute savings. The [article extraction benchmark](article-extraction.md) measures a separate task.
