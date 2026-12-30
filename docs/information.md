# Do similar sentences add information?

Use this audit to locate a small edit in otherwise similar prose. A changed unit, a new condition or a different person can matter more than the number of shared words. The audit produces evidence for inspection. It leaves selection, sentence review and document matching unchanged.

## Try three paragraphs

Save this software example as `readings.jsonl`.

```jsonl
{"id":"one","text":"The laboratory recorded a reading of 12 mW during the final test. In other words, the laboratory recorded a reading of 12 milliwatts during the final test."}
{"id":"two","text":"The laboratory recorded a reading of 12 mW during the final test. The laboratory recorded a reading of 12 MW during the final test."}
{"id":"three","text":"The laboratory recorded a reading of 12 mW during the final test. The laboratory recorded a reading of 12 mW during the final test because the detector had cooled overnight."}
```

```sh
python -m klaryon filter readings.jsonl --out runs/readings --audit-information
```

All three records should reach `clean.jsonl`. The review queue should be empty. Look at `blocks[0].information.examples[0]` on each line of `audit.jsonl`.

| Row | Kind | What to check |
| --- | --- | --- |
| 1 | `restatement` | The introductory phrase and spelling of the unit differ. |
| 2 | `changed` | The unit changes from milliwatts to megawatts. |
| 3 | `added_clause` | A reason follows the earlier wording. |

For a standalone paragraph, use the same inspector directly.

```python
from klaryon import inspect_information

first = "The editor checked the original report on Friday."
second = "The original report was checked by the editor on Friday."
paragraph = first + " " + second
report = inspect_information(paragraph)
pair, = report.examples
assert pair.kind == "restatement" and "voice" in pair.transformations
assert paragraph[pair.source_start:pair.source_end] == first
assert paragraph[pair.start:pair.end] == second
```

In a run, the offsets count Unicode characters within the normalized and masked paragraph. To slice the decoded clean document, add the paragraph's `clean_start` to each position. Starts count from zero and ends are exclusive. The audit contains no sentence text.

## Interpreting the evidence

- Only intact, retained paragraph blocks in written documents qualify. The summary counts partial paragraphs separately under `skipped_partial`. A quoted passage, inline literal, URL or recognized contact interrupts comparisons. No pair crosses that gap or a paragraph boundary.
- The inspector uses a window of eight preceding sentence positions, including short sentences. Paragraphs over 32,768 characters are skipped. Each eligible sentence needs a final period, question mark or exclamation mark, at most 4,096 characters, at least six words after normalization and three distinct terms outside a short list of common words. Boundaries are heuristic.
- `copy` indicates the same text after NFC normalization and whitespace folding. `restatement` requires an exact match after the [listed transformations](../klaryon/information.py). These cover a few introductory phrases, contractions, wordy expressions, spelled-out units after numbers and simple past passive sentences with an explicit agent. Case-sensitive unit spellings stay distinct. No quantities are converted.
- `added_clause` and `shortened` share the complete earlier or later statement up to its period, followed by a recognized clause opener. A restriction can reverse the practical meaning of the shorter version.
- `changed` requires three shared distinctive terms and five shared words. Twice the count of shared words, including multiplicities, divided by the total words in both sentences must reach two thirds. The `changes` list identifies signals such as word order, number, case or negation. `unit_or_label` can be any word directly after a number. A match is a prompt to read both sentences.
- Each sentence contributes at most one pair. A copy takes priority over a restatement, then shared vocabulary and recency break ties. `examples` shows up to eight pairs per paragraph. Counts include all matches. The paired word counts refer to the comparison forms.
- `by_cue` counts sentences with explicit examples, definitions, reasons, conditions or measurements. `sentences_with_cues` counts each such sentence once, and `cue_examples` locates up to eight. `framed` counts eligible sentences with a recognized introduction. A cue can occur in a paragraph with only one eligible sentence and status `no_comparison`.

The expressions are mostly English. A correct explanation can have no cues. Repeated wording can aid comprehension, and a measurement can be wrong. No field is a quality score or a measure of training savings.

## Reproduce the checks

```sh
python -B -m experiments.information
python -B -m experiments.information --web dev
python -B -m experiments.information --web test
```

The [first experiment](../experiments/information.py) checks both arrival orders and both character ranges. It includes cases used to develop the rules. The last two commands use the existing [local article fixture](evaluation.md) without fetching pages. Reusing these pages provides a regression check.

| Constructed intervention | Correct class and offsets | Total |
| --- | ---: | ---: |
| Exact copy, introductory phrase or simple active/passive equivalent | 72 | 72 |
| Unit abbreviation and full spelling | 20 | 20 |
| Changed day, negation, modality, actor roles or question mark | 120 | 120 |
| Changed sign, amount or unit | 60 | 60 |
| Added or removed clause | 24 | 24 |
| Free rewording | 0 | 12 |

Of the 12 loosely reworded pairs, eight had no match and four were marked changed. These rules cannot establish general semantic equivalence.

On the 122 unmodified test pages, 726 of 2,048 retained paragraphs allowed comparisons. The audit located three similar pairs with changes. Of 3,085 eligible sentences, 221 had at least one cue. These natural examples have no labels for usefulness or equivalence.

We also reused the [873 leading segments](../reports/sentence-repetition.md) to construct isolated pairs. Full copy detection succeeded on 785 pairs. Adding an introductory phrase produced the expected restatement on 784. With a short reading label attached to both segments, changing the amount, unit case or sign yielded 786 correctly located changes in each trial. The other 87 in each trial were unmatched. None of the three interventions produced a false repeat label. These trials test the inspector directly. They do not measure the quality of the complete filtering pipeline.
