# Sentence repetition study

[Aggregate results](sentence-repetition.json) · [Review policy](../docs/sentence-repetition.md) · [Web experiment](../experiments/repeat_web.py) · [Pair experiment](../experiments/repetition.py)

We froze the detector at `88c7e19`. These are diagnostics on existing evaluation fixtures. The same splits have been used in previous experiments. No source text is included in the aggregate report.

## Unmodified web pages

On the 122 test pages in the [Scrapinghub benchmark](https://github.com/scrapinghub/article-extraction-benchmark/tree/4a3bc979f76c0df73cb95fe272e2fc1b96f9f010), the parser produced **5,371 paragraph blocks** before structural decisions. Enabling sentence repetition review produced zero matches and changed zero clean page outputs. The development split also produced zero matches across 59 pages.

These multilingual pages have article extraction references and no sentence-copy labels. The experiment provides no estimate of recall on naturally occurring repetition or of training savings.

## Controlled web paragraph recovery

We selected paragraphs retained by the default policy, excluding masked contacts, links and HTML literal spans. A simple expression selects the first segment beginning with an ASCII letter, ending in a period, question mark or exclamation mark and containing at least eight whitespace-separated parts. It can mistake an abbreviation for the end. The detector uses its own boundaries.

We inserted copies immediately after that segment and filtered each changed paragraph in isolation. Recovery requires every word and punctuation mark of the original paragraph in order after collapsing whitespace. Each trial uses the same 873 original test paragraphs.

| Extra copies | Default restored | With review restored | Default empty | With review empty |
| --- | ---: | ---: | ---: | ---: |
| One | 0 | 785 | 0 | 0 |
| Two | 0 | 785 | 427 | 43 |

With two inserted copies, 384 previously rejected paragraphs passed the structural check after review. An output can be nonempty and still contain a repetition. In a post-run diagnostic, 76 of the 88 unrestored cases in each trial had a recognized literal or a double quote in the inserted segment. This association alone cannot establish the cause of every miss.

## Controlled sentence pairs

We used the [ETS GUG data](https://github.com/EducationalTestingService/gug-data/tree/5f2c5c023a20fdc18ecc3e2630bb0d71898e4277) from [Heilman et al. (2014)](https://aclanthology.org/P14-2029/) under [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/). Of 754 scored test rows, 72 had fewer than eight whitespace-separated parts, 15 more lacked ending punctuation and one contained a reserved delimiter. The remaining 666 rows each supplied one pair per intervention. A fixed sentence separated the two occurrences. Expert ratings did not determine duplicate labels.

| Inserted pair | Exactly one match with correct rule and both offsets | Missed |
| --- | ---: | ---: |
| Identical sentences | 658 / 666 | 8 |
| Comma after “However” added or removed | 662 / 666 | 4 |
| “do not” and “don’t” | 662 / 666 | 4 |

Seven control families changed the year, modality, negation, acronym case or word order, or put the second occurrence inside quotation marks or inline code. There were zero warnings across 4,662 constructed controls. These reuse the same rows and cover a narrow set of transformations. The untouched single-sentence rows also produced zero warnings.

## Follow-up on numbered records

We used the same leading segments as the web paragraph experiment. Each intervention builds a separate paragraph with eight entries. A record number precedes the original segment. The three sequences use numbers 1 through 8, numbers 1 through 7 followed by a second 7, or eight copies of number 1. Repeated numbers carry precisely the same text. A clean restoration must retain each distinct entry once in order after whitespace collapse. Whole review requires the complete masked paragraph in a single review record. These are separate outcomes.

The default structural pass dropped all 873 test paragraphs in each intervention. With `--review-repeats` enabled, we compared the filter at `9ca1c32` with the [variation check](../klaryon/repetition.py). Each row accounts for the full set of 873 trials.

| Record numbers | Version | Clean restoration | Whole paragraph in review | Dropped |
| --- | --- | ---: | ---: | ---: |
| All different | Prior | 0 | 63 | 810 |
| All different | With variation check | 0 | 872 | 1 |
| One duplicate | Prior | 1 | 63 | 809 |
| One duplicate | With variation check | 1 | 871 | 1 |
| All identical | Prior | 786 | 63 | 24 |
| All identical | With variation check | 786 | 76 | 11 |

Four of five initial misses on the development split ended at a possible abbreviation. The fifth had an unmatched opening quote. We added a tentative split for whole-block review and protected unresolved quotation marks. All 659 development paragraphs with different numbers reached review. In a post-run check, the remaining test miss contained an at-sign, which makes a sentence ineligible for matching. A small change can trigger review even when it is a typo.

The original natural and inserted-copy results above were unchanged. Across 8,199 untouched paragraphs on 181 pages there were no unresolved loops of this type. This reused fixture checks regressions and controlled interventions. It provides no estimate of natural frequency or review workload in another corpus.

## Reproduce

Run from a checkout. The first two commands fetch missing evaluation data or verify local files. A previously downloaded web archive can be supplied with `--archive PATH`.

```sh
python -m experiments.prepare
python -m experiments.repetition --fetch --split dev
python -m experiments.repetition --split test
python -m experiments.repeat_web --split dev
python -m experiments.repeat_web --split test
```

Add `--series` to either web command to include the numbered-record trials. The `varying_loop` count is a subset of `whole_review`. The `other` field counts outcomes outside the three table columns. To reproduce the prior comparison, run the same experiment code with the `klaryon` package from `9ca1c32`.

Each evaluation accepts `--save` with a new JSON path. Compare its output with the corresponding experiment and split in the aggregate file. Keep evaluation fixtures out of training and tokenizer data.
