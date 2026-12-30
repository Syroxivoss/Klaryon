"""Run controlled sentence-copy probes on the pinned ETS GUG evaluation data.

The expert labels identify scored learner sentences. They do not label duplicates.
The interventions below define the expected review spans independently.
"""

from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from . import english as gug

# Each pair receives the same learner sentence. Keep one unrelated sentence
# between the two occurrences and compute offsets before running the detector.
_SPACER = " A second reader took notes. "
_COPIES = {
    "exact": ("{}", "{}", "sentence_copy"),
    "however_comma": ("However, the note says: {}", "However the note says: {}", "sentence_variant"),
    "contraction": ("We do not endorse this claim: {}", "We don’t endorse this claim: {}",
                    "sentence_variant"),
}
_PROTECTED = {
    "year": ("The 2024 report says: {}", "The 2025 report says: {}"),
    "modality": ("The editor may print this text: {}", "The editor must print this text: {}"),
    "negation": ("We do endorse this claim: {}", "We do not endorse this claim: {}"),
    "acronym": ("The label reads US: {}", "The label reads us: {}"),
    "word_order": ("Alex sent Kim this message: {}", "Kim sent Alex this message: {}"),
    "quote": ("{}", "“{}”"),
    "code": ("{}", "`{}`"),
}


def _rows(raw: bytes, split: str):
    if split not in {"dev", "test"}:
        raise ValueError("Select dev or test")
    lines = raw.decode("utf-8-sig").splitlines()
    if not lines or lines[0] != gug._HEADER:
        raise ValueError("Expected ETS GUG annotation header")
    seen = set()
    for number, line in enumerate(lines[1:], start=2):
        fields = line.split("\t")
        if len(fields) != 6:
            raise ValueError(f"Invalid GUG row at line {number}")
        key, text, label, _, _, partition = fields
        if not key or key in seen or label not in {"1", "2", "3", "4", "0", "O"}:
            raise ValueError(f"Invalid GUG ID or label at line {number}")
        seen.add(key)
        if partition == split:
            yield text, label


def _skip_reason(text: str) -> str | None:
    if len(text.split()) < 8:
        return "too_short"
    if not text.endswith((".", "!", "?")):
        return "missing_terminal"
    if any(c in text for c in "“”`"):
        return "nested_delimiter"
    return None


def _probe(detector, text: str, left: str, right: str, rule: str | None, counts: Counter):
    source, target = left.format(text), right.format(text)
    offset = len(source) + len(_SPACER)
    end = offset + len(target)
    hits = tuple(detector(source + _SPACER + target))
    if rule is None:
        counts["any_hit"] += bool(hits)
        counts["target_hit"] += any(h.start < end and h.end > offset for h in hits)
    elif not hits:
        counts["missed"] += 1
    else:
        hit = hits[0]
        exact = (len(hits) == 1 and (hit.source_start, hit.source_end) == (0, len(source))
                 and (hit.start, hit.end, hit.rule) == (offset, end, rule))
        counts["strict" if exact else "other"] += 1


def evaluate(raw: bytes, split: str, detector) -> dict:
    """Compare labeled interventions on the same eligible rows. Emit counts only."""
    copies = {key: Counter(strict=0, missed=0, other=0) for key in _COPIES}
    protected = {key: Counter(any_hit=0, target_hit=0) for key in _PROTECTED}
    skipped = Counter(too_short=0, missing_terminal=0, nested_delimiter=0)
    original = Counter(total=0, flagged_rows=0, findings=0)
    eligible = nonordinal = 0
    for original_text, label in _rows(raw, split):
        if label in {"0", "O"}:
            nonordinal += 1
            continue
        hits = tuple(detector(original_text))
        original["total"] += 1
        original["flagged_rows"] += bool(hits)
        original["findings"] += len(hits)
        text = original_text.strip()
        if reason := _skip_reason(text):
            skipped[reason] += 1
            continue
        eligible += 1
        for name, (left, right, rule) in _COPIES.items():
            _probe(detector, text, left, right, rule, copies[name])
        for name, (left, right) in _PROTECTED.items():
            _probe(detector, text, left, right, None, protected[name])
    if not original["total"]:
        raise ValueError(f"No ordinal rows in {split}")
    return {
        "source": "ETS GUG, Heilman et al. (2014), https://aclanthology.org/P14-2029/",
        "license": "CC BY-NC-SA 4.0",
        "fixture_revision": gug.COMMIT,
        "fixture_sha256": sha256(raw).hexdigest(),
        "split": split,
        "excluded_nonordinal": nonordinal,
        "original": dict(original),
        "eligibility": "Grades 1–4. Strip outer whitespace, require at least eight whitespace-"
                       "separated parts, a final .?! mark and no curly double quotes or backticks. "
                       "Count only the first exclusion per row.",
        "skipped": dict(skipped),
        "eligible": eligible,
        "copies": {k: {"total": eligible, **v} for k, v in copies.items()},
        "protected": {k: {"total": eligible, **v} for k, v in protected.items()},
        "interpretation": "Each eligible row supplies one pair per family with one spacer sentence. "
                          "Strict requires a single match with both spans and the expected rule. "
                          "Missed means no matches. Other counts all remaining positive cases. "
                          "Any hit counts protected cases with a warning anywhere. Target hit "
                          "requires overlap with the second span. Original warnings are unlabeled. "
                          "Controlled probes do not estimate natural duplicate prevalence.",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=("dev", "test"), default="dev")
    parser.add_argument("--data", type=Path, default=gug.DEFAULT_DATA)
    parser.add_argument("--fetch", action="store_true", help="Fetch the pinned TSV only if missing")
    parser.add_argument("--save", type=Path, help="New JSON report path")
    args = parser.parse_args()
    from klaryon import inspect_repetition

    try:
        raw = gug.load_data(args.data, fetch=args.fetch)
        report = evaluate(raw, args.split, inspect_repetition)
        output = json.dumps(report, indent=2, allow_nan=False)
        if args.save:
            args.save.parent.mkdir(parents=True, exist_ok=True)
            with args.save.open("x", encoding="utf-8") as stream:
                stream.write(output + "\n")
        print(output)
    except (OSError, ValueError) as exc:
        parser.exit(1, f"Evaluation failed: {exc}\n")


if __name__ == "__main__":
    main()
