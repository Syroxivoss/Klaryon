# Blind passage review

Find out what the filters lose and what they keep. A reader judges passages without seeing any filter decisions. Klaryon then compares the answers with three local settings.

| Setting | What Klaryon runs |
| --- | --- |
| `baseline` | Fixed sequential rules |
| `combined` | Default document filter |
| `article` | Combined filter with `--article-body` |

These checks measure **selection of visible blocks** before document matching, cross-document checks or source review. They do not measure model quality. They cannot detect content that all three readers failed to extract. Use [independent reference text](evaluation.md) to check for that loss.

## Try one document

Save the following as `harbour.html`.

```html
<main>
  <h1>Harbour survey</h1>
  <p>We visited the harbour before the morning tide covered the lower part of the stone wall.</p>
  <h2>Water depth</h2>
  <p>At noon the survey boat recorded a depth of twelve metres near the old landing stage.</p>
  <figure><figcaption>A second reading at the wall showed a drop of two metres.</figcaption></figure>
  <p>The afternoon readings followed the same pattern as the previous three observations.</p>
  <nav>Earlier surveys</nav>
</main>
```

Choose new paths. The page is private and contains text.

```sh
python -m klaryon sample harbour.html --size 4 --disagreements 2 --seed 7 --out runs/harbour.html
```

This example has seven nonblank blocks. Four are drawn at random. Two more come from the remaining blocks on which the filters disagree about the retained text. Klaryon shuffles all six cards together. Neither the order nor the HTML data identifies which filter kept a passage. Keep the terminal summary and the source away from readers during the review.

1. Open `runs/harbour.html` offline. Decide whether the highlighted text belongs in the cleaned document. Use **Read nearby text** if the passage needs context. A code example may be easier to read with **Use fixed-width text**.
2. Choose **Keep all**, **Leave out**, **Mixed** or **Unsure**. The keyboard shortcuts are 1 through 4. J and K move forward and back. Turn off automatic advance to stay on a card.
3. Choose **Save answers**. Save the JSON file as `runs/answers.json`. Check the file before closing the page. You can resume later with **Load answers**. Nothing is sent to a service. A conflicting import leaves the current work intact.
4. Score the answers against the original input.

```sh
python -m klaryon score-sample harbour.html runs/answers.json --examples 3
```

The title, for example, may be useful to someone building a searchable library. An editor extracting only the article body may want to omit it. Set the reading goal before reviewers start.

## Read the counts

The two groups in `results` answer different questions.

- `random` includes every card drawn at random, even when the filters disagree. Use this group to estimate how often a policy keeps useful passages in the sampled material.
- `disagreements` contains only the extra cards. Inspect these to understand what changed. Keep them out of estimates for the random group.

Within each group, `labels` counts all answers, conflicts and pending cards. Each entry in `policies` splits the two clear judgments by how much text reached the clean document.

| Reader judgment | `all` | `part` | `none` |
| --- | --- | --- | --- |
| `keep` | Fully retained | Some text missing | Completely missing |
| `omit` | Entire passage left in | Some unwanted text left in | Fully excluded |

For example, to count useful blocks the article setting missed entirely, look at `results.random.policies.article.keep.none`. A block sent to review counts as excluded. If only a small link symbol was removed, the block counts as partially retained. Inspect the original to judge whether a partial decision matters.

Only `keep` and `omit` contribute to these tables. Report the number of mixed, unsure, pending and conflicting cards separately. Never count unresolved cases as successes. Tiny samples, many unanswered questions and repeated passages all limit the conclusions.

With `--examples`, the report lists numeric locations for up to that many cases per category and group. `record` starts at 1 and `block` at 0. Use the same input with [preview](preview.md) to inspect those positions. The report omits excerpts and document IDs.

Several readers can answer separate copies of the same questionnaire. Supply the saved answer files together. A card is counted once. Blank entries do not overrule answers. If distinct answers appear for the same card, the result is a conflict. Use only the final copy from each reader.

## Compare the same passages

Two settings can keep the same number of passages while losing different paragraphs. Add `--paired` to scoring. Existing questionnaires and answers work as before.

```sh
python -m klaryon score-sample harbour.html runs/answers.json --paired --examples 2
```

For example, open `results.random.pairs.baseline_vs_article.keep`. The first setting is `baseline`, the second is `article`. For each pair, read `keep` and `omit` separately.

| Field | When the reader chose `keep` | When the reader chose `omit` |
| --- | --- | --- |
| `exact.both` | Both retained the entire passage | Both excluded it |
| `exact.first_only` | Only the first retained it all | Only the first excluded it completely |
| `exact.second_only` | Only the second retained it all | Only the second excluded it completely |
| `exact.neither` | Neither retained it all | Neither excluded it completely |

A partial result never counts as exact. For finer detail, read `outcomes` by first setting, then second. For example, `outcomes.none.all` counts passages that went from absent to complete. `outcomes.part.part` means that both kept some text. They may have kept different words. Each table sums to the corresponding `keep` or `omit` count. Unresolved answers appear only in the original label counts and follow-up examples.

Use `--examples` to include the first few locations where only one setting met the reader's choice. The limit applies separately to each direction, pair, label and draw. Each topic gets its own counts. Locations appear only in the overall results. Keep the random draw separate from the extra disagreements.

## Sampling and privacy

- The input can use any [supported local format](../README.md), including gzip. Start with a small, permitted file. Keep file choices, order, seeds and sample sizes fixed.
- The draw is uniform over nonblank masked **block positions**. A long page with many blocks has more chances to appear. Identical passages at different positions can both appear. The draw does not balance sites or documents.
- The sample size defaults to 75, with no additional disagreements. Request at least one random block and at most 500 cards in total. A group with too few eligible blocks appears in full. No card is repeated to meet a quota.
- The seed is an integer from 0 to 4294967295. It defaults to 0. Independent rankings of input positions control the random draw, the extra draw and the final order. Changing the number of extra cards leaves the random draw intact. Keep the input order fixed.
- The page includes up to 8,192 characters per passage and 240 characters from each immediate neighbor in the same document. A clipped passage can only be marked unsure or left open. [Contact masking](contact-masking.md) has limits. Treat the page as sensitive even if you see no contact details.
- The answer file contains a sample key, draw settings and a list of choices. Scoring reads the full source again and checks that the input, sample and recorded policy outcomes agree. The key detects accidental mismatches. It does not authenticate a reviewer or prevent someone with the source from rerunning the filters.
- Klaryon reads each record once and shares masking and word counts across the three policies. Only the article setting sees the optional layout evidence. A page-wide form can require separate checks for affected regions. The sampler stops if block counts or masked texts differ. It keeps a bounded number of cards, plus the current document, its decisions and a temporary index of document IDs. No new training file is created.

## Check shared parsing

From the repository root, you can verify the decisions against three independent calls and time the selection step.

```sh
python -m experiments.sample_speed harbour.html --repeats 6
```

Each turn includes reading the local file, checking IDs, masking, choosing up to 300 random and 100 extra blocks and computing the sample key. It excludes the initial decision check, HTML output and human reading time. The order of the two methods alternates. Both must produce the same sample in every trial. Use a representative input and an even number of trials when comparing times. The report contains counts and timings only.

## Give each topic its own draw

A file with many paragraphs can dominate a single draw. For a fixed number of questions per topic, keep each topic in its own file. Reuse `harbour.html` and save this second document as `birds.txt`.

```text
First sightings

We counted nine birds before the sun reached the far edge of the marsh.

The last flock landed on the far bank just before noon.
```

```sh
python -m klaryon sample harbour.html --topic birds.txt --size 2 --disagreements 2 --seed 7 --out runs/topics.html
```

Choose two passages per file, then draw up to two extra disagreements from the remaining positions in **both files together**. A topic can contribute no extras. Save the answers from `runs/topics.html` as `runs/topics.json` and supply the same files in the same order.

```sh
python -m klaryon score-sample harbour.html runs/topics.json --topic birds.txt --examples 3
```

Repeat `--topic FILE` once for each additional file. Put the answer files together before the options when scoring several readers. For four topics with 75 random questions each and 100 extra disagreements, request `--size 75 --disagreements 100`. The total request must fit within 500 questions even if some files have fewer passages.

- The first input is topic 1. Each additional file gets the next number. File names, topic numbers and the source labels in records stay off the cards and answer files. The text itself may reveal the subject.
- The terminal summary includes `topics` in input order. Each entry shows its population, actual draw sizes and clipped count. The score also includes separate results per topic. Compare their random results individually. The combined counts describe the cards shown. A balanced draw can give short files much more weight than their share of the original paragraphs.
- Examples appear only in the combined results. Record numbers continue across files. Subtract a topic's `first_record` from the example's `record` and add 1 to find the record in that file. The block number stays the same.
- Document IDs must be unique within each file. A second file with all the same parsed records in the same order is rejected. Overlapping files can still repeat passages. Check for [shared content](overlap.md) before grouping sources.
