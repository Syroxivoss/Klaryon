"""Check controlled revisions and optional local web references for false matches."""

from argparse import ArgumentParser
from collections import Counter
from collections.abc import Iterable
import json
from pathlib import Path

from klaryon import filter_document
from klaryon.dedup import Deduplicator

from .compare import host_key, load_fixture, split_id
from .prepare import COMMIT, DEFAULT_FOLDER, DIGEST


_INTRO = (
    "The museum opened a reading room beside the workshop where visitors can "
    "examine original maps and handwritten notes from the expeditions. Volunteers "
    "have arranged the material by region and translated the surviving captions."
)
_END = (
    "Each display includes a short explanation of the recording process and a "
    "description of the tools used in the field. A separate cabinet contains "
    "letters from the families that donated photographs to the town archive."
)
_REVISIONS = {
    "weekday": ("The reading room opens every Monday.", "The reading room opens every Friday."),
    "month": ("The exhibition ends in October.", "The exhibition ends in November."),
    "written_number": ("The report covers eleven years.", "The report covers twelve years."),
    "quantity": ("They catalogued 41 items.", "They catalogued 42 items."),
    "unit": ("The scale displays grams.", "The scale displays kilograms."),
    "unit_case": ("The equipment records values in mW.", "The equipment records values in MW."),
    "role": ("The teachers recorded each visit.", "The students recorded each visit."),
    "direction": ("Use the northern entrance.", "Use the southern entrance."),
    "sequence": ("Ask before entering the room.", "Ask after entering the room."),
    "modality": ("Visitors could wait outside.", "Visitors should wait outside."),
    "negation": ("They did agree to donate it.", "They did not agree to donate it."),
    "polarity": ("The findings were positive.", "The findings were negative."),
    "punctuation": ("The entrance is closed.", "The entrance is closed?"),
    "single_letter": ("The morning display opens here.", "The mourning display opens here."),
    "word_order": ("The guide thanked the donor.", "The donor thanked the guide."),
    "trailing_fact": ("Please arrive early.", "Please arrive early. Closed."),
}
_VARIANTS = {
    "identical": ("The doors open today.", "The doors open today."),
    "typography": ("The curator's notes remain available.", "The curator’s notes remain available."),
    "vowel_omission": ("The windows overlook the harbour.", "The windws overlook the harbour."),
    "transposition": ("The windows overlook the harbour.", "The windwos overlook the harbour."),
    "substitution": ("The windows overlook the harbour.", "The windaws overlook the harbour."),
}


def pairs(first: str, second: str):
    """Move the edit between the start, middle and end of the same document."""
    for before, after in (("", _INTRO + " " + _END), (_INTRO, _END), (_INTRO + " " + _END, "")):
        a = f"{before} {first} {after}".strip()
        b = f"{before} {second} {after}".strip()
        yield a, b
        yield b, a


def _measure(changes: dict) -> dict:
    results = {}
    for change, texts in changes.items():
        counts = Counter(pairs=0, exact=0, near=0, retained=0)
        for first, second in pairs(*texts):
            with Deduplicator(near=True) as index:
                if index.check("a", first) is not None:
                    raise RuntimeError("Unexpected first match")
                duplicate = index.check("b", second)
            counts["pairs"] += 1
            counts[duplicate.kind if duplicate else "retained"] += 1
        results[change] = dict(counts)
    return results


def evaluate() -> dict:
    return {"scope": "Synthetic document pairs with three edit locations and two arrival orders.",
            "revisions": _measure(_REVISIONS), "variants": _measure(_VARIANTS)}


def measure_web(articles: Iterable[str]) -> dict:
    """Use a fresh index per pair. Exclusions stay in the reported denominators."""
    names = ("weekday", "unit_case", "quantity", "vowel_omission", "transposition")
    edits = _REVISIONS | _VARIANTS
    paired = {name: Counter(pairs=0, candidates=0, excluded=0, near=0) for name in names}
    natural = Counter(articles=0, candidates=0, exact=0)
    with Deduplicator(near=False, audit_near=True) as index:
        for article in articles:
            original = filter_document(article).text
            match, hit = index.assess(str(natural["articles"]), original)
            natural["articles"] += 1
            natural["candidates"] += hit is not None
            natural["exact"] += match is not None
            for name in names:
                first, second = edits[name]
                stats = paired[name]
                with Deduplicator(near=True, audit_near=True) as pair:
                    pair.assess("a", original + "\n\n" + first)
                    duplicate, candidate = pair.assess("b", original + "\n\n" + second)
                    stats["pairs"] += 1
                    stats["excluded"] += pair.coverage["eligible"] != 2
                    stats["candidates"] += candidate is not None
                    stats["near"] += duplicate is not None and duplicate.kind == "near"
        coverage = dict(index.coverage)
    return {"natural": dict(natural), "coverage": coverage,
            "paired": {k: dict(v) for k, v in paired.items()}}


def web_report(folder: Path, split: str) -> dict:
    if split not in {"dev", "test"}:
        raise ValueError("Select dev or test")
    truth, _ = load_fixture(folder)
    articles = (row["articleBody"] for _, row in sorted(truth.items())
                if split_id(host_key(row["url"])) == split)
    return {
        "fixture_revision": COMMIT, "fixture_sha256": DIGEST, "split": split,
        "scope": "Default retained reference text, then pairs with one synthetic final paragraph. "
                 "Each pair has a fresh near index. Natural similarity has no correctness labels.",
        **measure_web(articles),
    }


def main() -> None:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--web", choices=("dev", "test"), help="Use a verified local split")
    parser.add_argument("--data", type=Path, default=DEFAULT_FOLDER)
    args = parser.parse_args()
    try:
        report = web_report(args.data, args.web) if args.web else evaluate()
        print(json.dumps(report, indent=2, allow_nan=False))
    except (ValueError, OSError) as exc:
        parser.exit(1, f"Evaluation failed: {exc}\n")


if __name__ == "__main__":
    main()
