# Review extraction noise in local files

A web page, an optical character recognition transcript and a spreadsheet export carry different kinds of debris. Use `--review-noise` to isolate selected artifacts before they can cause an entire paragraph to fail the structural checks. Original files stay untouched.

## File conventions

| File | Unit of processing |
| --- | --- |
| `.txt`, `.md`, `.markdown` | One plain text document with basic Markdown boundaries |
| `.html`, `.htm` | One local HTML page |
| `.xml`, `.nxml`, `.jats` | One [JATS journal article](jats.md) |
| `.srt`, `.vtt` | One [subtitle document](subtitles.md) with cue times kept in review |
| `.jsonl`, `.ndjson` | One JSON object per line with a string `id` and exactly one string field named `html`, `text` or `jats` |
| `.csv`, `.tsv` | One record per row, with unique, nonempty column names including `id` and exactly one of `html`, `text` or `jats` |

Each extension also supports a final `.gz` suffix. The reader accepts UTF-8 with an optional BOM at the start of the file. JSON records must use standard JSON numbers and unique keys. Delimited files may contain quoted line breaks and escaped double quotes. The optional `source` column enables [source grouping](source-review.md). Other extra columns are ignored. IDs must be unique, nonblank and at most 256 characters. Use opaque IDs because they appear in the audit.

The 16 MiB limit applies after decompression to each single document, JSON line or complete delimited row, including continued lines and terminators. Total dataset size is independent of that per-record check. For scans and PDFs, supply the extracted text. Klaryon does not run OCR, parse PDF files or download URLs.

## Wrapped transcripts

The default reader treats `2021. The library reopened.` at the start of a line as a numbered list item. In a wrapped transcript, the year can finish the preceding sentence. Use `--wrapped-prose` when blank lines mark the true paragraphs. Use `--review-noise` as well to send page labels and subtitle cues to review.

```python
from klaryon import filter_document

scan = "The project began in\nPage 8 of 20\n2021. The reading was\n- 5 degrees."
checked = filter_document(scan, wrapped_prose=True, review_noise=True)
assert checked.text == "The project began in 2021. The reading was - 5 degrees."
assert [d.block.text for d in checked.decisions if d.action == "review"] == ["Page 8 of 20"]
```

This setting applies to plain text and text fields in record files, including compressed inputs. HTML keeps its own structure. Blank lines and code fences still end a paragraph. A block consisting entirely of marked lines retains its list, heading or quotation structure with the prefixes intact. In mixed paragraphs, single line breaks become spaces. Noise review can reconnect prose around layout markers even after a period. It still splits at damaged sentences. Use the default for documents that mix Markdown headings and lists with prose on adjacent lines.

## Follow a paragraph

```python
from klaryon import filter_document

source = (
    "The archive opened its doors on Monday.\n"
    "Page 8 of 20\n"
    "Visitors found a collection of hand-drawn maps."
)
result = filter_document(source, review_noise=True)
assert [item.action for item in result.decisions] == ["keep", "review", "keep"]
assert result.decisions[1].reasons == ("page_counter",)
assert "Page 8" not in result.text
```

[The reader](../klaryon/records.py) decodes one record at a time. [The extractor](../klaryon/html.py) preserves plain text line breaks until [the noise checks](../klaryon/noise.py) have inspected each line. Three links on separate lines do not qualify as a single link list. Remaining prose still passes through the [structural and optional language checks](../klaryon/quality.py).

If a page label or timecode interrupts an unfinished sentence inside one paragraph, the filter rejoins the words before checking for short fragments and duplicates. For example, `I did not` followed by a page counter and `approve the use of this material.` stays together. The counter gets its own review entry. The filter never reconnects across a blank line or a recognized Markdown block boundary. A missing period can make two separate sentences look connected. Compare the resulting text and use block indices only within the run that generated them.

An abbreviation such as `Dr.` can occur just before the break. The filter handles neighboring menus, link lists and spaced lettering together with the page label or timecode, while recording a separate review entry for each. A damaged sentence blocks joining.

For a menu or link list alone in the default layout, Klaryon looks for a number in running prose followed by a recognized unit, or a final English negation followed by a lowercase continuation, a recognizable amount or an emphasized word with a determiner or pronoun. For example, the following measurement stays together.

```python
from klaryon import filter_document

measurement = "The change never exceeded -2.5\nHome | Products | Contact | Help\n°C over the entire study."
checked = filter_document(measurement, review_noise=True)
assert checked.text == "The change never exceeded -2.5 °C over the entire study."
assert [d.reasons for d in checked.decisions if d.action == "review"] == [("navigation_line",)]
```

Independent lowercase text following a negation can still look like a continuation. A short label or an unfamiliar measurement unit can cause a real continuation to be missed. Preserve blank lines between unrelated passages and inspect results on the intended source. See the [controlled recovery study](../reports/noise-recovery.md) for examples of how to measure losses.

## What triggers review

| Reason | Evidence |
| --- | --- |
| `page_counter` | A standalone page label and two page numbers |
| `subtitle_timecode` | Two timecodes with milliseconds on a standalone cue line |
| `navigation_line` | Four to sixteen short entries, at least two distinct known interface labels, no digits or recognized English negations |
| `link_list` | At least three HTTP or HTTPS links with optional separators and a recognized heading such as `Sources` or `See also` |
| `spaced_letters` | At least eight isolated Latin letters occupying most of a sentence |
| `encoding_damage` | At least two replacement characters or recognized encoding artifacts in one sentence |

These checks do not repair corrupted bytes. Example lines, intentional letter spacing and valid resource lists can look like noise. Short instructions accompanying links and numbered menu entries generally stay with the prose for the ordinary structural checks. This can leave real navigation in the output. The checks skip structured blocks and HTML paragraphs with recognized inline literal spans. In plain text, detected quoted or inline-code examples limit damage checks. The Markdown reader recognizes common boundaries and is not a full Markdown renderer.

```sh
python -m klaryon filter sample.ndjson.gz --review-noise --out runs/review
python -m klaryon filter sample.ndjson.gz --out runs/control
```

Compare `clean.jsonl` and `review.jsonl` between the two runs. Check both useful text lost and noise left behind. The audit contains numeric indices and rule names. Review text may contain sensitive content.

## Profiling before changing languages

Run the standard library profiler against a representative input with the desired options. Choose a new output folder for each run.

```sh
python -m cProfile -s tottime -m klaryon filter sample.ndjson.gz --review-noise --out runs/profile
```

Compare exclusive time in extraction, normalization and phrase indexing with file and SQLite time. If CPU work dominates, prototype a native implementation for that specific function. Compare decisions, Unicode handling, review spans, peak memory and end-to-end time against the Python implementation on the same machine. Measure throughput separately with profiling off.
