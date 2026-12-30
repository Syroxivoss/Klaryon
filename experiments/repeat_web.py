"""Audit untouched pages and recovery from injected copies in saved web paragraphs."""

from argparse import ArgumentParser
from collections import Counter
from collections.abc import Iterable
from dataclasses import replace
import json
from pathlib import Path
import re

from klaryon import filter_blocks
from klaryon.benchmark import _read_page
from klaryon.html import extract_html
from klaryon.sentences import protect_literals
from klaryon.types import Block

from .compare import host_key, load_fixture, split_id
from .prepare import COMMIT, DEFAULT_FOLDER, DIGEST

# Choose the intervention independently of the detector. A first period can
# be an abbreviation. Keep such cases in the denominator.
_FIRST = re.compile(r"^([A-Za-z][^.!?\n]{1,998}[.!?])(?=\s|$)")


def _first_sentence(block: Block) -> str | None:
    if block.literal_spans or block.link_ratio or block.kind != "paragraph":
        return None
    match = _FIRST.match(block.text)
    if match and len(match[1].split()) >= 8:
        return match[1]
    return None


def _compare_injection(block: Block, first: str, count: int, stats: Counter) -> None:
    extra = (" " + first) * count
    changed = replace(block, text=first + extra + block.text[len(first):])
    expected = " ".join(block.text.split())
    stats["total"] += 1
    for enabled, name in ((False, "default"), (True, "repeat_review")):
        result = filter_blocks([changed], review_repeats=enabled)
        restored = " ".join(result.text.split()) == expected
        stats[name + "_restored"] += restored
        stats[name + "_empty"] += not result.text
        if enabled:
            stats["recovered_loop"] += "recovered_loop" in result.decisions[0].reasons
            # Post-run diagnostic only. A quote mark may be unpaired and its
            # presence alone does not establish why the detector abstained.
            if not restored and (protect_literals(first, ()) != first
                                 or any(c in first for c in '"“”')):
                stats["unrestored_with_literal_or_quote"] += 1


_SERIES = {"different": range(1, 9), "mixed": (*range(1, 8), 7), "identical": (1,) * 8}


def _compare_series(block: Block, first: str, trials: dict) -> None:
    """Review coverage and clean restoration are separate outcomes."""
    for name, labels in _SERIES.items():
        entries = [f"Record {number} — {first}" for number in labels]
        expected = " ".join(" ".join(dict.fromkeys(entries)).split())
        changed = replace(block, text=" ".join(entries))
        original, = filter_blocks([changed]).decisions
        result = filter_blocks([changed], review_repeats=True)
        reviewed, = result.decisions
        stats = trials[name]
        stats["total"] += 1
        stats["default_dropped"] += original.action == "drop"
        if reviewed.action == "drop":
            stats["dropped"] += 1
        elif (reviewed.action == "review" and not reviewed.review_spans
              and reviewed.block.text == changed.text):
            stats["whole_review"] += 1
            stats["varying_loop"] += "varying_loop" in reviewed.reasons
        elif " ".join(result.text.split()) == expected:
            stats["restored"] += 1
        else:
            stats["other"] += 1


def measure(pages: Iterable[str], *, include_series: bool = False) -> dict:
    natural = Counter(pages=0, paragraphs=0, changed_pages=0, sentence_copy=0,
                      sentence_variant=0, protected_loop=0, recovered_loop=0)
    trials = {n: Counter(total=0, default_restored=0, default_empty=0,
                         repeat_review_restored=0, repeat_review_empty=0,
                         recovered_loop=0, unrestored_with_literal_or_quote=0) for n in (1, 2)}
    series = {name: Counter(total=0, default_dropped=0, whole_review=0, varying_loop=0,
                            restored=0, dropped=0, other=0) for name in _SERIES}
    for html in pages:
        blocks = extract_html(html)
        original = filter_blocks(blocks, web=True)
        reviewed = filter_blocks(blocks, web=True, review_repeats=True)
        natural["pages"] += 1
        natural["changed_pages"] += original.text != reviewed.text
        for old, new in zip(original.decisions, reviewed.decisions, strict=True):
            if old.block.kind != "paragraph":
                continue
            natural["paragraphs"] += 1
            natural["protected_loop"] += "protected_loop" in new.reasons
            natural["recovered_loop"] += "recovered_loop" in new.reasons
            for span in new.review_spans:
                natural.update(span.rules)
            if old.action != "keep" or old.masks:
                continue
            first = _first_sentence(old.block)
            if first:
                for count, stats in trials.items():
                    _compare_injection(old.block, first, count, stats)
                if include_series:
                    _compare_series(old.block, first, series)
    result = {"natural": dict(natural), "injected": {str(n): dict(s) for n, s in trials.items()}}
    if include_series:
        result["series"] = {name: dict(s) for name, s in series.items()}
    return result


def evaluate(folder: Path, split: str, *, include_series: bool = False) -> dict:
    if split not in {"dev", "test"}:
        raise ValueError("Select dev or test")
    truth, _ = load_fixture(folder)
    keys = [k for k, row in sorted(truth.items()) if split_id(host_key(row["url"])) == split]
    return {
        "fixture_revision": COMMIT, "fixture_sha256": DIGEST, "split": split,
        "source": "Scrapinghub article extraction benchmark",
        "interpretation": "Natural counts use full HTML without duplicate labels. "
                          "Inject one or two extra copies of a leading segment into a retained "
                          "paragraph, then filter it in isolation. Restored means the complete "
                          "original text after whitespace collapse. Empty is a separate count.",
        **measure((_read_page(folder, key) for key in keys), include_series=include_series),
    }


def main() -> None:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=DEFAULT_FOLDER)
    parser.add_argument("--split", choices=("dev", "test"), default="dev")
    parser.add_argument("--series", action="store_true",
                        help="Also test numbered series with different, mixed and identical labels")
    parser.add_argument("--save", type=Path)
    args = parser.parse_args()
    try:
        output = json.dumps(evaluate(args.data, args.split, include_series=args.series),
                            indent=2, allow_nan=False)
        if args.save:
            args.save.parent.mkdir(parents=True, exist_ok=True)
            with args.save.open("x", encoding="utf-8") as stream:
                stream.write(output + "\n")
        print(output)
    except (OSError, ValueError) as exc:
        parser.exit(1, f"Evaluation failed: {exc}\n")


if __name__ == "__main__":
    main()
