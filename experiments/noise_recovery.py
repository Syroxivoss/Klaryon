"""Measure text preservation after inserting a page label or a subtitle cue."""

from argparse import ArgumentParser
from collections import Counter
from collections.abc import Iterable
import json
from pathlib import Path
import re

from klaryon import Result, filter_document

from .compare import host_key, load_fixture, split_id
from .prepare import COMMIT, DEFAULT_FOLDER, DIGEST


_PAGE = ("Page 8 of 20", ("page_counter",))
_TIME = ("00:01:02,003 --> 00:01:06,200", ("subtitle_timecode",))
_MENU = ("Home | Products | Contact | Sign in", ("navigation_line",))
_CASES = {"page_counter": [_PAGE], "subtitle_timecode": [_TIME], "menu_and_page": [_MENU, _PAGE]}
_NEGATION = re.compile(r"\b(?:no|not|never|none|neither|nor|without|cannot|unless|except|[a-z]+n['’]t)\b", re.I)
_NUMBER = re.compile(r"[+\-−]?\d+(?:[.,:/]\d+)*%?")
_WORD = re.compile(r"\w+")


def _lost(pattern: re.Pattern, original: str, candidate: str) -> bool:
    # Count occurrences so losing one of two identical markers is visible.
    return bool(Counter(pattern.findall(original)) - Counter(pattern.findall(candidate)))


def _queue(result: Result) -> list:
    return [(d.block.text, d.reasons) for d in result.decisions if d.action == "review"]


def _trial(left: str, right: str, markers: list, wrapped: Result, stats: Counter,
           *, wrapped_prose: bool) -> None:
    expected = f"{left} {right}"
    source = "\n".join([left, *(text for text, _ in markers), right])
    control = filter_document(source, wrapped_prose=wrapped_prose)
    candidate = filter_document(source, review_noise=True, wrapped_prose=wrapped_prose)
    retained = " ".join(candidate.text.split())
    queue = _queue(candidate)
    same_text = retained == expected
    exact_review = queue == markers
    stats["trials"] += 1
    stats["default_text_restored"] += " ".join(control.text.split()) == expected
    stats["text_restored"] += same_text
    stats["exact_review"] += exact_review
    stats["restored_and_reviewed"] += same_text and exact_review
    stats["matches_wrapped_control"] += (
        candidate.text.split() == wrapped.text.split()
        and Counter(queue) == Counter(_queue(wrapped)) + Counter(markers)
    )
    stats["empty"] += not retained
    stats["number_loss"] += _lost(_NUMBER, expected, retained)
    stats["negation_loss"] += _lost(_NEGATION, expected, retained)


def measure(articles: Iterable[str], *, wrapped_prose: bool = False) -> dict:
    """Use untouched articles for change counts and isolated paragraphs for probes."""
    natural = Counter(articles=0, changed_articles=0, paragraphs=0, eligible=0,
                      excluded_by_filter=0, masked=0, short=0)
    wrapping = Counter(trials=0, default_changed=0, review_changed=0)
    layout = Counter(changed_articles=0, word_loss=0, number_loss=0, negation_loss=0)
    trials = {rule: Counter(trials=0, default_text_restored=0, text_restored=0,
                            exact_review=0, restored_and_reviewed=0, empty=0,
                            matches_wrapped_control=0, number_loss=0, negation_loss=0)
              for rule in _CASES}
    for article in articles:
        # Select exactly the same probes in both layouts, even when Markdown
        # parsing changes a paragraph boundary on the untouched article.
        original = filter_document(article)
        control = filter_document(article, wrapped_prose=True) if wrapped_prose else original
        if original.text != control.text:
            layout["changed_articles"] += 1
            layout["word_loss"] += _lost(_WORD, original.text, control.text)
            layout["number_loss"] += _lost(_NUMBER, original.text, control.text)
            layout["negation_loss"] += _lost(_NEGATION, original.text, control.text)
        reviewed = filter_document(article, review_noise=True, wrapped_prose=wrapped_prose)
        natural["articles"] += 1
        natural["changed_articles"] += control.text != reviewed.text
        for decision in original.decisions:
            if decision.block.kind != "paragraph":
                continue
            natural["paragraphs"] += 1
            if decision.action != "keep":
                natural["excluded_by_filter"] += 1
                continue
            if decision.masks:
                natural["masked"] += 1
                continue
            words = decision.block.text.split()
            if len(words) < 8:
                natural["short"] += 1
                continue
            natural["eligible"] += 1
            # Stress short prefixes and suffixes. Neither split uses detector output.
            for gap in (3, len(words) - 3):
                left, right = " ".join(words[:gap]), " ".join(words[gap:])
                # A new line can itself turn a number or dash into a Markdown list.
                source = f"{left}\n{right}"
                plain = filter_document(source, wrapped_prose=wrapped_prose)
                wrapped = filter_document(source, review_noise=True, wrapped_prose=wrapped_prose)
                wrapping["trials"] += 1
                wrapping["default_changed"] += plain.text.split() != words
                wrapping["review_changed"] += wrapped.text.split() != words
                for rule, markers in _CASES.items():
                    _trial(left, right, markers, wrapped, trials[rule], wrapped_prose=wrapped_prose)
    return {"natural": dict(natural), "wrap_only": dict(wrapping),
            **({"wrapped_prose": dict(layout)} if wrapped_prose else {}),
            "injected": {k: dict(v) for k, v in trials.items()}}


def evaluate(folder: Path, split: str, *, wrapped_prose: bool = False) -> dict:
    if split not in {"dev", "test"}:
        raise ValueError("Select dev or test")
    truth, _ = load_fixture(folder)
    articles = (row["articleBody"] for _, row in sorted(truth.items())
                if split_id(host_key(row["url"])) == split)
    return {
        "fixture_revision": COMMIT, "fixture_sha256": DIGEST, "split": split,
        "source": "Scrapinghub reference article bodies as plain text",
        "interpretation": "Natural changes compare clean text with review off and on. "
                          "Each eligible paragraph receives each marker sequence after its third word "
                          "and before its final three words in separate trials. Strict recovery "
                          "requires the original text after whitespace folding and exactly "
                          "the inserted markers in order with the expected rules. Wrap-only "
                          "changes stay in the denominator.",
        **measure(articles, wrapped_prose=wrapped_prose),
    }


def main() -> None:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=DEFAULT_FOLDER)
    parser.add_argument("--split", choices=("dev", "test"), default="dev")
    parser.add_argument("--wrapped-prose", action="store_true",
                        help="Compare noise review on and off inside the wrapped prose layout")
    parser.add_argument("--save", type=Path)
    args = parser.parse_args()
    try:
        report = evaluate(args.data, args.split, wrapped_prose=args.wrapped_prose)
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
