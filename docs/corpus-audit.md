# Comparing documents before training

A document is one JSONL record, such as a saved web page, a manual or an article. A record can contain many paragraphs. Each audit uses the retained paragraph text, including surviving runs in partially reviewed paragraphs. Headings, code blocks and review text are excluded. These diagnostics leave the clean file and review queue unchanged.

## Try five documents

Save the following software fixture as `sample.jsonl`. Keep fixtures separate from training data.

```jsonl
{"id":"A","text":"The library opens its reading room on Fridays."}
{"id":"B","text":"The library opens its reading room on Fridays. Maps are available at the main desk."}
{"id":"C","text":"The library opens its reading room on Saturdays."}
{"id":"D","text":"Maps are available at the main desk."}
{"id":"E","text":"Visitors can reserve a place by telephone."}
```

```sh
python -m klaryon filter sample.jsonl --out runs/library --audit-density --audit-corpus
```

In `audit.jsonl`, compare these expected counts in the document-level `corpus` object. A phrase is a run of five consecutive words inside a sentence. Each distinct phrase counts once per document.

| ID | Distinct phrases | New on arrival | Exclusive after the full scan |
| --- | ---: | ---: | ---: |
| A | 4 | 4 | 0 |
| B | 7 | 3 | 0 |
| C | 4 | 1 | 1 |
| D | 3 | 0 | 0 |
| E | 3 | 3 | 3 |

A appears novel because it arrives first. B later repeats all of A and contains all of D. In C, changing Friday to Saturday creates only one new phrase. That single change could alter a visitor's plans. None of these counts can tell which schedule is correct.

Now check `corpus.sentence_reuse`. A and B share the same eight-word sentence. In A, `longest.other_row` points to clean row 2. In B it points back to row 1. C has eight eligible words and zero shared words. The seven-word sentence about maps falls below the length threshold, so D and E have no eligible words. The summary counts 16 shared words out of 24 eligible words.

## How to read the fields

[Document density](../klaryon/density.py) is measured for every input ID when enabled, including documents later excluded by matching.

- `trigram_diversity` divides distinct three-word sequences by total occurrences. Three-word and five-word sequences reset at detected sentence boundaries, including punctuation followed by a closing quote, and at line breaks in retained prose. The extractor joins soft wraps before the audit. The word scanner normalizes Unicode and case and keeps numbers. Word counts are independent of a training tokenizer.
- `lexical_diversity_50` averages the distinct fraction over every moving window of 50 retained words. It is null below 50 words. These vocabulary windows can span multiple sentences.
- `compressed_fraction` divides the byte length of level-1 zlib output by the UTF-8 length of retained prose. It is null below 512 bytes. Random strings can compress poorly, so a high value alone gives no evidence of educational value.
- `status` distinguishes measured records, empty prose, text without three-word sequences and inputs beyond 262,144 retained characters. A skipped measurement is not a zero quality grade.

[Corpus comparison](../klaryon/corpus.py) uses only written documents. Documents without prose terms contribute no vocabulary or phrases. The temporary index is private to one run. Process each dataset split independently to avoid transferring information between training and evaluation.

| Field | Reading |
| --- | --- |
| `terms`, `unique_terms` | Word occurrences and distinct words in the document. |
| `shared_terms` | Distinct words also present in another written document. |
| `mean_idf` | Mean of `1 + ln((1 + N) / (1 + df))` over distinct words, where N counts written documents with words and df counts documents containing the word. Null for empty vocabulary. |
| `unique_phrases` | Distinct five-word sequences in this document. |
| `new_phrases`, `novelty` | Count and fraction unseen in earlier written documents. The fraction is null when no phrase is available. |
| `exclusive_phrases` | Distinct sequences in this document and no other written document. |

## Finding a shared sentence

The `sentence_reuse` object measures how much eligible prose also occurs in another written document. A sentence needs at least eight words and a final period, question mark or exclamation mark, optionally followed by closing quotes or brackets. The detector skips sentences with `[EMAIL]` or `[IP]` placeholders. It folds whitespace and normalizes Unicode to NFC. Case, signs, punctuation, word order and numbers all matter. Sentence boundaries are heuristic.

- `eligible_sentences` and `eligible_words` count occurrences. Repetition within one document alone cannot make a sentence shared.
- `shared_sentences` and `shared_words` also count occurrences. Once a second document contains the sentence, each occurrence in either document counts once, regardless of the number of matches elsewhere.
- `shared_fraction` divides shared words by eligible words. It is null when there are no eligible words.
- `longest` is null without a match. Otherwise `words` gives the length, with the earliest local occurrence breaking ties. Use `text[start:end]` on this document's decoded clean text. The peer is `other_row` in **clean.jsonl**, counting from 1. Slice that record's text with `other_start` and `other_end`. Offsets count Unicode characters from zero and exclude the end. They include intervening headings, code and blank lines, and refer to the masked output.

Compare `summary.json`'s `corpus.documents_with_shared_phrases` with `corpus.sentence_reuse.documents_with_shared_sentences`. The latter object also contains `distinct_shared_sentences` and totals for eligible and shared words. Its fraction uses those totals. For example, in the 122 reference article bodies of the local Scrapinghub test split, 66 documents shared at least one five-word sequence. Only two shared a complete eligible sentence, accounting for 46 of 78,389 eligible words. This measures overlap on one fixture. It gives no estimate of how much text can safely be removed.

The first pass tracks phrase ownership and sentence locations in SQLite using 128-bit fingerprints. A phrase loses its exclusive owner when a second written document contains it. The second pass fills in final counts in the staged audit. It requires no additional pass over the raw web pages. With a fixed set of written documents, exclusivity, sentence coverage and IDF are independent of arrival order. First-wins document matching can change that set.

## Engineering limits

Both options are off by default. The exact phrase index can use substantial temporary disk space on a large corpus. Fingerprint collisions are possible. Protect scratch storage and output files, including IDs. Hashing repeated words does not anonymize the source. Short phrases, changed punctuation, paraphrases, repeated technical definitions and alternate word forms can all mislead these metrics.

For timing the existing filtering pipeline on locally prepared pages, run `python -m experiments.throughput`. The extended timing profile enables English and repeat review, coherence and document density. Add `--include-corpus` for a separate `corpus_audit` profile using combined filtering, exact deduplication and the corpus index. It checks aggregate counts across trials on both HTML and reference text. Do not extrapolate those timings to indexing a large collection.

## Measure the index separately

From a checkout, use synthetic documents to time the temporary index without any external files.

```sh
python -B -m experiments.corpus_speed --scale 1000 --repeats 3
```

The experiment rotates four groups containing mostly distinct phrases, frequent reuse, short records and long records. It checks every serialized audit row and the final counts across trials. A change in either stops the experiment. The report includes Python and SQLite versions, document and phrase counts, median wall times and the final temporary database size. The size excludes transient journals and the two audit files. Input generation happens outside the timer.

The index flushes at 4,096 accumulated entries. A sorted batch uses statements with at most 128 keys each. SQLite uses a cache target of 8 MiB for this temporary index. Larger collections still use disk, and this target does not cap total process memory. The final document lookups share a single transaction. If the output stream fails, the derived tables roll back and the filter leaves the run unpublished.
