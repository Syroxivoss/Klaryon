# What Klaryon kept on 122 unseen pages

The combined policy recovered more article text than the fixed rules. Its F1 score increased by **2.42 points** on a 0–100 scale. An established extractor, Trafilatura, still scored **3.78 points higher** on the same sample.

This measures article-body extraction only. We have not established a reduction in training time, a gain in model quality or an improvement in grammatical accuracy.

## Held-out results

The test covers 122 saved pages from 85 hostnames. Precision asks how much of the extracted text belongs to the reference article. Recall asks how much of the article was recovered. Both compare sequences of four words. A higher F1 reflects a better balance between the two.

| Method | Precision | Recall | F1 | Exact match |
| --- | ---: | ---: | ---: | ---: |
| Fixed rules | 91.17 | 88.90 | 90.02 | 13.11% |
| **Klaryon combined** | **91.50** | **93.40** | **92.44** | **17.21%** |
| Archived Trafilatura 2.0.0 | 93.99 | 98.55 | 96.21 | 29.51% |

Both Klaryon modes returned two empty predictions. The reference extractor was scored from archived output and was not timed. Its configuration and postprocessing differ from ours.

### How often the combined policy helped

| Page-level outcome compared with fixed rules | Pages |
| --- | ---: |
| Higher F1 | 66 |
| Same F1 | 20 |
| Lower F1 | 36 |

Mean paired page F1 improved by 2.76 points. A 2,000-draw bootstrap over hostnames gives a descriptive 95% interval of +0.37 to +5.08 points. The headline improvement of 2.42 points measures a different quantity, the change in the harmonic mean of aggregate precision and recall. [How scoring works](../docs/evaluation.md)

### Development and timing

On the 59 development pages from 41 other hosts, fixed rules scored 86.76 and the combined policy scored 94.82. We adjusted handling of detached blocks on these pages. Only the held-out results above estimate how well those choices transferred.

The initial local run used Python 3.14.11 on Windows. Each Klaryon mode took about 1.59 seconds of parsing and filtering for the 122 test pages. This single run excludes disk input, scoring, document matching and output writes. It cannot establish a speed advantage.

## What to investigate next

1. Audit the 36 regressions and two empty predictions by block type. Treat them as development material for the next version.
2. Use a fresh English sample for new comparisons. Include short answers, tutorials, lists, tables, code and long articles. Annotate useful text independently of our rules.
3. Compare training at equal token budgets, then compare the total cost of reaching a fixed validation target. See the [pilot design](../docs/training-pilot.md).

## Reproduction record

- Filter revision `a422928`, protocol revision `17e9286`.
- [Pinned source fixture](https://github.com/scrapinghub/article-extraction-benchmark/tree/4a3bc979f76c0df73cb95fe272e2fc1b96f9f010) and [measurement protocol](../docs/evaluation.md).
- [Aggregate JSON](article-extraction.json). Raw HTML, individual article bodies and URLs are excluded.
