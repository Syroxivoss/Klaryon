# Training pilot design

**Status** · Proposed experiment. No model has been trained. All sizes below are starting points, not measured throughput or cost.

## Research question

For English web text, can a context-aware decision keep useful material that sequential rules discard, while matching or lowering the cost of reaching a fixed validation loss?

### Why test the combination?

The [RefinedWeb study, Tables 4 and 5](https://arxiv.org/pdf/2306.01116#page=7) reported 52.7, 54.3 and 56.2 percent average zero-shot accuracy for its raw English baseline, filtered data and filtered plus deduplicated data, respectively. The 1B-parameter runs each used 27 billion tokens. In the OSCAR-22.01 comparison, deduplication alone scored 55.6 percent and the combined method scored 55.4. Extra rules can remove valuable text.

[FineWeb, Section 3.6](https://arxiv.org/pdf/2406.17557#page=7) combined document-level punctuation, repetition and short-line checks. [DCLM, Table 3](https://arxiv.org/pdf/2406.11794#page=8) also found meaningful differences between extracting HTML directly and using ready-made plain text. These studies motivate the controls. Their numbers are not Klaryon results.

## Stage 1. Build and audit a separate English sample

Use permitted English pages from a fixed [Common Crawl capture](https://index.commoncrawl.org/). Request HTML responses in [WARC](https://commoncrawl.org/blog/navigating-the-warc-file-format), since pre-extracted WET files omit structure. Respect the [source terms](https://commoncrawl.org/terms-of-use). Record capture identifiers, document provenance, sampling seed and content categories. Keep raw data and contact information private.

Start with about 1,000 pages across at least 20 sites. Cover news, explanations, technical documentation and narrative prose. Separate sites and near-copy groups across training, validation and final test splits before learning the tokenizer or computing corpus statistics. Exclude all article benchmark material.

Have reviewers label 75 random blocks per category without seeing the filters' decisions. Independently review up to 100 disagreements drawn from the remaining positions. Report useful text lost, irrelevant text retained and unresolved blocks. Do not mix the deliberate disagreements into the random sample rates.

Use the [blind sample tool](samples.md) with one input per category. Supply the first file as the main input and the other three with `--topic FILE`. Use `--size 75 --disagreements 100` and a seed chosen in advance. The extra cases are drawn across all four categories together. Keep the files and order fixed for scoring. Report actual counts by category and flag any shortfall.

## Stage 2. Compare two training runs

Expand the training pool until both policies supply the token budget without cycling through scarce records. If either falls short, reduce the budget equally. Keep the parser, contact masking, duplicate policy and content proportions constant.

| Setting | Initial choice |
| --- | --- |
| Control and candidate | Fixed sequential rules and combined policy |
| Initialization | Save identical untrained weights once and restart each run from them |
| Tokenization | One byte-level BPE vocabulary of 8,192 entries, built only on shared training data |
| Model | Approximately 14M parameters with tied embeddings, 6 layers, 6 heads, width 384 and context 256 |
| Initial budget | 4 sequences × 256 tokens × 4 accumulation steps × 2,500 updates = 10,240,000 tokens per run |
| Hardware check | Measure memory and throughput over 100 warm-up steps. Restart both runs with matched settings |
| Validation | Every 250 updates, compare next-token loss on the same untouched documents by category |

Only train the target model. Exclude model-generated labels, synthetic chat records, teacher outputs and the test fixtures from the data. The [BPE implementation guide](https://huggingface.co/learn/llm-course/en/chapter6/8) and [training from scratch](https://huggingface.co/learn/llm-course/en/chapter7/6) provide technical references for the future trainer.

## Stage 3. Decide whether to scale

Compare the mean validation loss across the four categories and disclose each individual change. [Paloma](https://arxiv.org/abs/2312.10523) illustrates how a single pooled score can hide differences across text types.

Set a validation target before the comparison. Measure elapsed time, CPU time, GPU time and data preparation separately. Include extraction, reading, writing and validation in total runtime. Do not extrapolate a saving if a run never reaches the target.

Repeat the strongest comparison with at least three matched seeds. Release the final test only after freezing choices. A short run is an experiment about data selection, not a claim about full pretraining or chatbot quality.
