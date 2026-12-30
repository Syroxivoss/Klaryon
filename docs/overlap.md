# Check for overlap between two splits

Run the filter separately on two local files. Then check whether the same text appears in both outputs. The command verifies each run, compares written text with optional checks on the original inputs, and returns counts without changing either directory. It never adds a match to the removal policy.

## Try two files

Save these two records as `first.jsonl`.

```jsonl
{"id":"a","source":"site-a","text":"The library opens its reading room on Fridays."}
{"id":"b","source":"site-b","text":"A volunteer collected the donated books near the door."}
```

Save the next two records as `second.jsonl`.

```jsonl
{"id":"x","source":"site-b","text":"The library opens its reading room on Saturdays."}
{"id":"y","source":"site-c","text":"The library opens its reading room on Fridays. Maps are available downstairs."}
```

```sh
python -m klaryon filter first.jsonl --out runs/first
python -m klaryon filter second.jsonl --out runs/second
python -m klaryon overlap runs/first runs/second --examples 2
```

The result has one distinct shared sentence and zero shared documents. The sentence about Fridays appears in row 1 on the left and row 2 on the right. Changing the weekday prevents a match. The four-word sentence about maps falls below the length threshold.

## Check the original source groups

Two files can contain different texts from the same publisher. When the split is intended to hold out whole publishers, check the opaque `source` keys on **every original input record** too.

```sh
python -m klaryon overlap runs/first runs/second --source-groups first.jsonl second.jsonl --examples 2
```

In the example above, the volunteer story and the Saturday notice share a source. Look at `source_groups.examples` for input records 2 and 1. The Friday sentence matches across two other records. These are separate findings.

- Use the same key for each publisher across files. Keys are compared exactly, including case, whitespace and Unicode spelling. Klaryon never guesses a grouping from a URL or document ID. A missing, blank, invalid or overlong key stops this optional check. It accepts the [source column](source-review.md) in JSONL, NDJSON, CSV or TSV, including gzip.
- Each input must reproduce the parsed record checksum from its own run. This covers IDs, format, content, group and order. The group count includes records removed during filtering and deduplication. A source-specific rule can see these records before removal.
- `source_groups.distinct_shared` counts unique shared keys. Each side counts input `records`, distinct `groups` and `records_in_shared_groups`. Examples show the first record and full count on each side, with larger combined groups first. They use one-based input positions, excluding header rows and skipped blank lines. No key or document ID appears in the report.
- With this option, `text_overlap` describes the clean texts alone. The overall `overlap` and the optional exit status 3 cover text **or** group matches. The existing clean row and passage statistics still describe text alone.

A shared publisher may indicate a split mistake even when no passage matches. Different keys cannot guarantee independent sources or establish permission to use the text.

## Compare content before filtering

Masking can change a record. Filtering and deduplication can remove it entirely. Use `--originals` to compare the decoded content of all input records, even if an output directory has no clean text. This also catches a copied page with a new ID or source. The example files above have no identical original content, even though one sentence appears in both clean files.

```sh
python -m klaryon overlap runs/first runs/second --originals first.jsonl second.jsonl --examples 2
```

- Each file must reproduce its run's parsed input checksum. A record matches on the full content field alone, before cleanup. Different wrappers or declared formats can hold identical content. Spaces, line endings, case, punctuation, Unicode spelling and markup all matter. Empty or whitespace-only fields count toward `blank_records` and never match.
- In `originals`, `distinct_shared` counts nonblank values in both files. Each side reports total `records`, `blank_records`, `distinct_contents` and `records_with_shared_content`. If three rows on one side and two on the other all contain one identical page, expect one shared value with respective counts of three and two. Examples use the same **input record positions** and ordering as the source check. Clean row positions can differ.
- Add `--match-ids` only for stable IDs from a shared namespace. This produces `original_ids` with `distinct_shared` and, for each side, `records`, `distinct_ids` and `records_with_shared_ids`. It covers blank records too. Many unrelated files start numbering at 1. In particular, standalone documents automatically receive the ID `1`. Never infer duplication from these numbers.
- The inputs can include private fields that never survive filtering. Only fingerprints, positions and counts enter the temporary index. The result omits content, fingerprints, IDs and source keys. Treat positions as private too.

To check all three fields, supply both pairs of paths. Identical path pairs share one read. Each source key must be present when checking groups. The example reports one shared source, no shared IDs and no identical original content.

```sh
python -m klaryon overlap runs/first runs/second --originals first.jsonl second.jsonl --match-ids --source-groups first.jsonl second.jsonl --examples 2
```

## Find a passage inside longer text

Add `--passage-words` to compare consecutive groups of 8 to 64 words, even inside sentences. A longer width generally skips more common expressions. The following command also detects the eight-word passage shared by the first row on the left and the second on the right.

```sh
python -m klaryon overlap runs/first runs/second --passage-words 8 --examples 2
```

For example, “Yesterday **we saw the local team arrive on the ferry** before noon.” and “First **we saw the local team arrive on the ferry** this afternoon.” share nine consecutive words. They contribute two matching windows of eight words each. Neither full sentence would match on its own.

- `distinct_shared_passages` counts unique matching windows. On each side, `shared_passages` counts all occurrences and `shared_passage_fraction` divides by `eligible_passages`. These windows can overlap. Their counts cannot be converted directly to unique copied words.
- `shared_passage_regions` merges intersecting windows in each row. `covered_passage_words` counts each covered word position once. In the example above two windows form one region covering nine words. Two separate occurrences of the same words count separately. A region can combine matches against different documents on the other side.
- `documents_with_shared_passages` counts the affected rows. Each row contributes at most once to `documents_with_overlap`, even if it matches all three checks. The existing sentence and word counts remain specific to sentences.
- `examples.passages` gives paired positions for individual windows. `examples.passage_regions.left` and `.right` list the longest regions independently on each side, with earlier positions first on a tie. Use the same character offsets as for sentence locations. The result and exit status include passage matches only when the option is supplied.

This scan treats a whitespace-separated part containing a letter or digit as a word. It preserves case and attached punctuation, normalizes Unicode to NFC and folds spaces. A sign separated from a following number by spaces stays with the number. A line break, a punctuation-only part, a part containing a contact placeholder or a part longer than 256 characters breaks the window. Sentence endings inside a line do not. This makes the check suitable for text with spaces between words. It can miss differently punctuated passages or languages without word spaces.

Passage scanning requires extra CPU time and scratch space. Put the smaller split first. The temporary index holds the first side and only matching entries from the second. Switching the order swaps the counts on the two sides without changing the number of shared passages. For matches the command rereads and verifies both clean files to measure the covered regions.

## Check variants in spelling and punctuation

Use `--passage-mode folded` with `--passage-words` to look for possible copies even if the case of ordinary words or their surrounding punctuation changed. The mode affects passage counts, positions, covered words and the overlap flag. Whole-document and sentence checks stay exact under their usual rules. Both input directories stay untouched.

```sh
python -m klaryon overlap runs/first runs/second --passage-words 8 --passage-mode folded --examples 2
```

For example, “The library opens its reading room on Fridays.” and “THE LIBRARY opens its READING room on Fridays!” share one eight-word passage in folded mode. With the default `exact` setting they share none. The result identifies a nondefault mode in `passage_mode`. Offsets always refer to the original written text, including any punctuation attached to the first or last word.

- `folded` uses Unicode case folding. `turkish` handles dotted and dotless I first so that `İZMİR` matches `izmir` and `ISLAK` matches `ıslak`. Select the mode for the language of both files.
- On words made of letters, including contractions with internal apostrophes, these modes ignore common punctuation at the edges. They retain internal apostrophes and preserve the spelling of mixed parts such as `C++`, `x.y`, `-8` and `3.5mA`. They keep the part following a number case sensitive to distinguish units such as `12 mA` and `12 MA`, even at the start of a window. This can miss a copy if the preceding context differs.
- The same line breaks, contact placeholders and punctuation-only parts still interrupt passage comparisons. Neither mode checks meaning or translates text. Case can matter in names, code and abbreviations. Inspect the original contexts before acting on any flag. Use the default comparison as a separate control.

## Interpret a result

- `overlap` is true when at least one document, qualifying sentence, requested passage or requested input field appears on both sides. With any input check, `text_overlap` still describes the clean text alone. With `--fail-on-match`, the command still prints the result and exits with status 3 on a match. By default a successful comparison exits with status 0. A failed verification exits with status 1.
- `distinct_shared_documents` and `distinct_shared_sentences` count distinct matches across the two sides. A statement in a thousand documents on both sides counts once here.
- Under `left` and `right`, `documents_with_overlap` counts each affected row once. `exact_documents` and `documents_with_shared_sentences` can refer to the same row. Do not add them.
- `shared_sentences` and `shared_words` count occurrences, including repeats within a row. `shared_word_fraction` divides the latter by `eligible_words`. It is null when no sentence qualified.
- The default output contains counts only. `--examples N` adds up to N locations per match type, with a maximum of 100. Each pair points to the first occurrence on each side. Longer sentences appear first. Rows count from 1 in each `clean.jsonl`. Offsets count Unicode characters from 0 in the decoded `text` field. Slice `text[start:end]` to read a match.

Inspect the location and provenance of a flagged passage. A shared template can be harmless. A copied answer may require rebuilding the split. Use this check to investigate dataset separation before evaluation. Keep all evaluation material out of training.

## What qualifies

Whole documents must have identical written text, including case, code layout and punctuation. The check skips a whole document if it contains an `[EMAIL]` or `[IP]` placeholder. Other unmasked sentences in that document remain eligible.

Sentences use the [corpus audit](corpus-audit.md) rule. They need at least eight words, a recognized ending and no contact placeholder. Comparison normalizes Unicode to NFC and collapses whitespace within each sentence. It preserves case, signs, punctuation and digits. No sentence spans a line break. The scan covers the entire written text, including any sentence-like text inside code or headings. The separate corpus audit has access to block types and limits itself to prose.

The check requires two different directories with [stored checksums](verification.md). It creates a temporary SQLite index of fingerprints, counts and positions. It keeps no document text or IDs in that index. Each clean row must fit within 128 MiB of encoded JSON. Keep both runs and any saved reports private.

A zero count leaves open the possibility of short fragments, omitted records, translations, paraphrases and other near copies. Sentence detection is tuned to English. Fingerprints have a small collision risk. Check the original text before acting on a match.
