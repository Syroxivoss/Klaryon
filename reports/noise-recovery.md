# Preserving prose across page breaks

[Review rules](../docs/extraction-noise.md) · [Experiment](../experiments/noise_recovery.py) · [Fixture and split](../docs/evaluation.md)

We used the pinned Scrapinghub reference article bodies as plain text. These articles have appeared in earlier evaluations. We adjusted the rules on the development split, then ran the same procedure on the separate test hosts.

## Unmodified articles

We filtered complete reference articles with noise review off and on. Clean text was identical in all 59 development articles and all 122 test articles. The references have no labels for natural extraction noise. This comparison cannot establish how often the filter finds real artifacts or flags valid text incorrectly.

## Controlled interruptions

We selected paragraphs retained by the default filter, excluding masked contacts and paragraphs with fewer than eight whitespace-separated parts. Of 2,295 test paragraphs, 323 failed the initial filter, one contained a masked contact and 138 were too short. The remaining 1,833 supplied two insertion points each, after the third word and before the final three words.

We filtered each interrupted paragraph in isolation. A successful trial requires every original word and punctuation mark in order after whitespace folding. The review queue must contain exactly the inserted lines in order with the correct reasons. A correct queue alone is insufficient.

| Inserted lines | Strict recoveries | Correct queue | Number loss | English negation loss |
| --- | ---: | ---: | ---: | ---: |
| Page label | 3,654 / 3,666 | 3,658 | 3 | 0 |
| Subtitle cue | 3,654 / 3,666 | 3,658 | 3 | 0 |
| Menu followed by a page label | 3,654 / 3,666 | 3,658 | 3 | 0 |

The three scenarios reused the same positions and missed the same 12. The default filter restored zero interrupted paragraphs in each scenario. With review enabled, none became empty. Number and negation checks compare occurrence counts of recognized forms. The checks can miss changes in meaning even when every number and negation survives.

## What the controls show

Inserting only a line break changed the retained words at six test positions with either policy. These six remain in the denominator. For example, a year followed by a period at the start of a line can look like a numbered Markdown list. At six other positions the wrap alone preserved the words but adding the marker changed the result. The `matches_wrapped_control` diagnostic compares retained words and the counts of review entries with the wrapped paragraph plus the expected markers. It ignores queue order. The stricter recovery measure checks order against the original intervention.

On development data, the menu and page label together restored 1,125 of 2,430 trials using the filter at `28f60d2`. Numbers disappeared in 63 trials and English negations in 55. After grouping adjacent artifacts and protecting interrupted phrases, strict recovery reached 2,428 of 2,430. One trial lost a number and none lost a recognized negation. This comparison uses the same 1,215 development paragraphs on both runs.

These tests cover specific inserted lines in previously retained paragraphs. They cannot measure the quality of model training or generalize to arbitrary OCR damage. Keep the review option off by default and inspect samples from the intended source.

## Follow-up on wrapped transcripts

The optional `--wrapped-prose` setting treats unmarked paragraphs as soft-wrapped text. The experiment selects the original paragraphs with the default reader in both runs. This keeps both insertion points and all exclusions fixed. The following comparison reuses the test cases above after the original failure patterns had been observed. It is a regression check on familiar examples.

| Test outcome | Default layout | Wrapped prose |
| --- | ---: | ---: |
| Changed with a line break alone | 6 / 3,666 | 0 / 3,666 |
| Page label recovered | 3,654 / 3,666 | 3,666 / 3,666 |
| Subtitle cue recovered | 3,654 / 3,666 | 3,666 / 3,666 |
| Menu and page label recovered | 3,654 / 3,666 | 3,666 / 3,666 |

On development data the new layout recovered all 2,430 trials in each scenario. Switching layouts without injecting anything changed five of 59 development articles and four of 122 test articles. None lost a word, number or recognized English negation by occurrence count. The word check counts case-sensitive runs of Unicode word characters. Reordering or changing punctuation can still change meaning. Within the new layout, switching noise review on changed no unmodified articles in either split.

## Reproduce locally

Run from the repository root with the existing verified evaluation fixture in `work/scrapinghub`. The commands print only aggregate counts.

```sh
python -B -m experiments.noise_recovery --split dev
python -B -m experiments.noise_recovery --split test
python -B -m experiments.noise_recovery --split dev --wrapped-prose
python -B -m experiments.noise_recovery --split test --wrapped-prose
```

To repeat the development comparison, use the same experiment script with the earlier filter. Keep all raw data and any output from `--save` in a private evaluation directory.
