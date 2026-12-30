# Follow a sentence through Klaryon

Choose `--audit-english` for warnings in context or `--mode english` to move suspect sentences to review. Both run locally with the standard library. Use these on known English prose. Klaryon does not detect the document language.

## Keep the sentence in context

Save this software example as `room.txt`.

```text
The room is ready. She go home. We locked the door.
```

```sh
python -m klaryon filter room.txt --audit-english --out runs/room
python -m klaryon report runs/room --out runs/room-report.html
python -m klaryon preview room.txt --audit-english --out runs/room-preview.html
```

The clean output keeps all three sentences. The review file is empty. In the preview, choose **With warnings** and **Find in clean text**. The middle sentence stays between its neighbors. Expand the reason to see the `subject_agreement` rule.

- The audit leaves `clean.jsonl` and `review.jsonl` unchanged for a given `combined` or `baseline` run. The underlying filter can still send whole blocks to review. The two English options cannot be used together.
- In a full run, only written documents contribute. Warnings apply to retained prose paragraphs, including the surviving runs of a partly kept paragraph. The inspector protects literals and uses sentence boundaries in the original masked block. It ignores removed sentences and never joins words across a review gap.
- Each flagged block in `audit.jsonl` gets an `english_warnings` array. Each entry has `rules`, `start` and `end` in the masked block and `clean_start` and `clean_end` in the final document text. Both ranges count Python string positions from zero and exclude the end. For this example both are `[19, 31)`. The audit stores no excerpts.
- In `summary.json`, `english_audit` counts documents and prose blocks inspected, those with warnings, partially retained prose blocks, flagged sentences, characters in flagged sentences and hits by rule. One sentence can trigger multiple rules but counts once toward the sentence and character totals. The [report](report.md) lists the first six affected input records.

These counts describe a narrow set of surface patterns. A warning can occur in a useful passage. Reading the surrounding argument helps decide whether a change is warranted.

## A paragraph with one suspect sentence

Run this example from a checkout. The text is a software fixture.

```python
from klaryon import filter_document

paragraph = "The room is ready. She go home. We locked the door."
result = filter_document(paragraph, mode="english")
decision = result.decisions[0]
span, = decision.review_spans

assert decision.action == "partial"
assert (span.start, span.end) == (19, 31)
assert decision.block.text[span.start:span.end] == "She go home."
assert span.rules == ("subject_agreement",)
assert result.text == "The room is ready.\n\nWe locked the door."
```

1. [The structural pass](../klaryon/quality.py) checks for problems such as repeated navigation and missing context. The default `combined` policy also checks a small list of agreement patterns at the start of a paragraph. That check misses the middle sentence above. The `english` policy replaces it with a separate pass over retained prose paragraphs.
2. [The sentence inspector](../klaryon/english.py) finds likely sentence boundaries. It hides recognized quotes, URLs and inline code from the rules. It also receives protected spans from [the HTML parser](../klaryon/html.py) for elements such as `<q>` and `<code>`. A pronoun followed by an unexpected verb form triggers `subject_agreement` here.
3. [The decision](../klaryon/quality.py) groups all findings for one sentence into one span. A paragraph with surviving text gets `partial`. If all of the paragraph goes to review, it gets `review`. A blank line separates the surviving runs. Removing a sentence can still change the meaning of its neighbors.

Offsets count Unicode characters in `decision.block.text` after normalization and contact masking. The start is inclusive and the end is exclusive. Offsets cannot be applied directly to the raw HTML or its UTF-8 bytes.

## Check the beginning of a sentence

The inspector also examines up to four consecutive opening words. Punctuation, protected text and unexpected capitals interrupt this check. Short lists of known forms limit the guesses it makes.

| Warning | Sent for review | Left alone |
| --- | --- | --- |
| `subject_agreement` | She often go home. | Does she often go home? |
| `auxiliary_verb` | Can he goes home? | Did he found the school? |
| `singular_agreement` | My friend have a car. | I wish my friend were here. |
| `plural_agreement` | Children is waiting. | The color of the cars is red. |
| `existential_agreement` | There is several teachers. | There are a few teachers. |
| `missing_copula` | She very happy today. | I consider it very important. |
| `progressive_fragment` | They going home. | You going home? |
| `irregular_past` | We writed a letter. | We wrote a letter. |

These hints assume edited English prose. Dialogue, titles, quotations without recognizable boundaries, dialect and names may trigger unnecessary review. The filter never supplies a replacement verb. Inspect the original context before deciding whether to keep the sentence.

## Combining weak clues

For a sentence with at least six whitespace-separated parts and no protected text, `combined_surface` checks three families of evidence.

| Family | Examples |
| --- | --- |
| Case | A lowercase opening letter or lowercase English pronoun “i” |
| Punctuation | Unexpected spacing around a comma or a missing sentence ending |
| Spelling | A small list of frequent forms such as “thier” |

At least two families must agree. Two case problems still count as one family. Other rules can trigger independently. A finding is a request for review. An unflagged sentence can still be confusing, misleading or incorrect.

## Inspect a local run

```sh
python -m klaryon filter data.jsonl --mode english --out runs/english-review
```

[The writer](../klaryon/pipeline.py) saves the suspect sentence and its rule names in `review.jsonl`. The corresponding `audit.jsonl` entry records offsets and reasons without the sentence text. The summary counts sentences and individual rules separately. Several rules can apply to the same sentence. Treat review text as sensitive because contact masking is limited.

Use `inspect_english(text)` directly to inspect a single paragraph without structural filtering or contact masking. The [earlier evaluation](../reports/english-review.md) describes the difference between the two paths. It predates the opening checks.
