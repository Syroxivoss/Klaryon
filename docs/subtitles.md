# Read local subtitles

Pass a UTF-8 `.srt` or `.vtt` file to process a single timed transcript. A final `.gz` suffix works too. The file is one document, with the same 16 MiB limit after decompression as a text file. The reader operates on text files only.

## Try an interrupted sentence

Save this example as `signal.srt`.

```text
1
00:00:00,100 --> 00:00:02,000
Do not

2
00:00:02,050 --> 00:00:04,000
change the signal above 77

3
00:00:04,050 --> 00:00:06,200
MHz until the measurement ends.
```

```sh
python -m klaryon filter signal.srt --out runs/signal
python -m klaryon review runs/signal --out runs/cues.html
python -m klaryon report runs/signal --out runs/overview.html
python -m klaryon verify runs/signal --source signal.srt
```

The clean file contains “Do not change the signal above 77 MHz until the measurement ends.” The three timing rows remain in `review.jsonl`. The corresponding paragraph in `audit.jsonl` has `"cues": [1, 3]`. These numbers count cues in file order from 1, including both endpoints. The [review page](review.md) shows cue positions even with `--hide-text`.

## Read a WebVTT string

```python
from klaryon import filter_document

data = """WEBVTT

00:00.000 --> 00:01.000
<v A>Turn the handle

00:01.000 --> 00:02.500
<v A>until the mark is visible.

00:02.500 --> 00:03.200
<v B>Done.
"""
result = filter_document(data, input_format="vtt")
assert result.text == "Turn the handle until the mark is visible.\n\nDone."
```

Use `input_format="srt"` for an SRT string. Plain text, Markdown and record fields keep their existing behavior. Avoid copying a complete subtitle file into a plain text field, where numbers and dash prefixes can look like lists.

## Growing captions

The reader compares visible caption text in Unicode NFC. A composed letter and its decomposed spelling can represent the same words. The penultimate display needs at least four words containing at least three distinct case-folded forms. Word boundaries are identified before folding case so that a single name such as `İzmir` cannot satisfy two positions. An edit to a number, spelling or letter case still interrupts a growing caption.

Some captioning tools show the beginning of a sentence several times as new words arrive. Use `--review-repeats` in combined or English mode to send those earlier displays to review as `subtitle_preview`. The audit records their `covered_by_cue` and the review page points to the retained cue.

For example, three nearby cues may read “The team”, “The team returned to the station” and “The team returned to the station before dark.” The final sentence stays in the clean file. Without the option, the reader keeps the ordinary cue sequence.

The rule requires three to twelve consecutive cues that grow word by word, a consistent voice, nondecreasing times with gaps up to 150 milliseconds, a substantial penultimate display and a sentence ending on the last one. The final paragraph must survive intact after filtering and masking. If a copy cannot be confirmed, Klaryon uses its ordinary cue handling for that group. Short replies and revisions with changed words are outside this rule. Unlabeled speakers can be ambiguous, so check the review queue.

## Interpretation and limits

- Separate cues with a blank line. SRT accepts an optional numeric identifier and hours, minutes, seconds and milliseconds, such as `00:01:05,200`. A period can replace the comma. Standard coordinate fields are recognized.
- Start WebVTT with `WEBVTT` and a blank line after its header. Use a period for milliseconds. Hours are optional. Cue identifiers and common position, alignment, size, vertical and region settings stay with the timestamp. Headers, `NOTE`, `STYLE` and `REGION` blocks go to review as `subtitle_metadata`.
- Timing rows use `subtitle_timecode`. Recognized WebVTT voice labels and inline timestamps stay with the timing information. Basic formatting tags are removed and common entities decoded. Unrecognized markup can remain literal. Keep the source for the original formatting and exact times. The reader does not render styles.
- The combined and English modes keep short replies and repeated turns. Suspicious cues can go to review as `subtitle_check`. Ordinary sentence checks can still flag individual sentences. The fixed baseline applies its usual exclusions to dialogue. Markdown markers have no special meaning inside a cue.
- A nearby cue may continue an unfinished sentence when the speaker label stays the same and the gap is at most one second. Changes of voice, marked turns, overlap, metadata and larger gaps break the join. A capitalized word can signal a new turn. Abbreviations, common English negations and some measurement units permit continuation. Groups stop at twelve cues or before a join would exceed 4,096 characters. A single larger cue stays intact.
- Punctuation and voice labels are imperfect clues. Automatic captions may repeat earlier words, omit speakers or use other timing conventions. Check sample joins against the source. The reader rejects missing headers in WebVTT, reversed or incomplete timing pairs, unsupported settings and cues without text. A rejected file publishes no run.
- Cue IDs, notes, speakers and visible dialogue may contain personal information. [Contact masking](contact-masking.md) is incomplete. Keep the input, output and any review pages private.
