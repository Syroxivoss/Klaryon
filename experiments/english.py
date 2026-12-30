"""Compare English review flags on ETS GUG sentences, without scoring HTML.

Heilman et al. (2014), https://aclanthology.org/P14-2029/
ETS GUG data, CC BY-NC-SA 4.0. Only aggregate counts leave the evaluator.
"""

from __future__ import annotations

import argparse
from collections import Counter
from collections.abc import Callable, Iterable
from hashlib import sha256
import json
from pathlib import Path
from typing import TYPE_CHECKING, Protocol
import unicodedata
from urllib.request import urlopen

if TYPE_CHECKING:
    from klaryon import Result

COMMIT = "5f2c5c023a20fdc18ecc3e2630bb0d71898e4277"
URL = ("https://raw.githubusercontent.com/EducationalTestingService/gug-data/"
       f"{COMMIT}/gug_annotations.tsv")
DIGEST = "8a99e55dfef598b6a38e94948652924926216fb7cdc2140282e9bf68fd532613"
DEFAULT_DATA = Path("work/gug_annotations.tsv")
_MAX_BYTES = 4 * 1024**2
_HEADER = ("Id\tSentence\tExpert Judgement\tCrowd Flower Judgements\tAverage\tDataset")
_GROUPS = {"4": "4", "3": "3", "1-2": "12", "1": "1", "2": "2"}


class _Finding(Protocol):
    @property
    def rule(self) -> str: ...


def load_data(path: Path, *, fetch: bool = False) -> bytes:
    """Use a checked local copy, or explicitly opt in to a first download."""
    missing = not path.exists()
    if missing and not fetch:
        raise FileNotFoundError(f"Missing {path}. Use --fetch to request the pinned ETS data.")
    with (urlopen(URL, timeout=30) if missing else path.open("rb")) as source:
        raw = source.read(_MAX_BYTES + 1)
    if len(raw) > _MAX_BYTES or sha256(raw).hexdigest() != DIGEST:
        raise ValueError("Unexpected ETS data size or SHA-256 digest")
    if missing:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as out:
            out.write(raw)
    return raw


def _counts(total: int, flagged: int) -> dict:
    return {"total": total, "flagged": flagged, "rate": flagged / total if total else None}


def _summary(labels: Counter, flagged: Counter, hits: Counter) -> dict:
    groups = {}
    for name, included in _GROUPS.items():
        groups[name] = _counts(sum(labels[x] for x in included),
                               sum(flagged[x] for x in included))
    n = flagged.total()
    return {
        **_counts(labels.total(), n),
        "by_expert": groups,
        "fraction_flagged_label_1_to_3": (n - flagged["4"]) / n if n else None,
        "rule_hits": dict(sorted(hits.items())),
    }


def _pipeline_summary(rows: list[tuple[str, str]], run: Callable[[str, str], Result]) -> dict:
    """Run one plain-text document per example, without cross-document matching."""
    results = {}
    for mode in ("combined", "english"):
        labels, empty, partial = Counter(), Counter(), Counter()
        reasons = {key: Counter() for key in "1234"}
        for label, text in rows:
            result = run(text, mode)
            labels[label] += 1
            if not result.text:
                empty[label] += 1
                # A document contributes at most once to each reason.
                reasons[label].update({r for d in result.decisions for r in d.reasons})
            elif any(d.action != "keep" for d in result.decisions):
                partial[label] += 1
        groups = {}
        for name, included in _GROUPS.items():
            counts = sum((reasons[x] for x in included), Counter())
            groups[name] = {
                "total": sum(labels[x] for x in included),
                "empty": sum(empty[x] for x in included),
                "partial": sum(partial[x] for x in included),
                "empty_reasons": dict(sorted(counts.items())),
            }
        results[mode] = {"by_expert": groups, "empty": empty.total(), "partial": partial.total()}
    return results


def evaluate(
    raw: bytes,
    split: str,
    legacy: Callable[[str], object],
    inspect: Callable[[str], Iterable[_Finding]],
    *,
    pipeline: Callable[[str, str], Result] | None = None,
) -> dict:
    """Score only the requested split. Audit overlap independently of the rules."""
    if split not in {"dev", "test"}:
        raise ValueError("Select dev or test")
    lines = raw.decode("utf-8-sig").splitlines()
    if not lines or lines[0] != _HEADER:
        raise ValueError("Expected ETS GUG annotation header")
    normalized: dict[str, set[str]] = {s: set() for s in ("train", "dev", "test")}
    seen = set()
    labels = Counter()
    rows = []
    flags = {name: Counter() for name in ("baseline", "without_surface", "english")}
    hits = {name: Counter() for name in flags}
    for line_number, line in enumerate(lines[1:], start=2):
        # Plain TSV. The sentence can contain literal quote characters.
        fields = line.split("\t")
        if len(fields) != 6:
            raise ValueError(f"Invalid GUG row at line {line_number}")
        key, text, label, _, _, partition = fields
        if not key or key in seen:
            raise ValueError(f"Invalid or repeated ID at line {line_number}")
        seen.add(key)
        if label in {"0", "O"}:  # Other/Incomplete has no ordinal score.
            continue
        if label not in {"1", "2", "3", "4"} or partition not in normalized:
            raise ValueError(f"Unknown label or split at line {line_number}")
        normalized[partition].add(" ".join(unicodedata.normalize("NFKC", text).casefold().split()))
        if partition != split:
            continue
        labels[label] += 1
        if pipeline is not None:
            rows.append((label, text))
        if legacy(text):
            flags["baseline"][label] += 1
            hits["baseline"]["agreement"] += 1
        rules = {finding.rule for finding in inspect(text)}
        # Remove only the joint surface check on exactly the same sentences.
        if other := rules - {"combined_surface"}:
            flags["without_surface"][label] += 1
            hits["without_surface"].update(other)
        if rules:
            flags["english"][label] += 1
            hits["english"].update(rules)
    if not labels:
        raise ValueError(f"No ordinal rows in {split}")
    report = {
        "split": split,
        "rows": labels.total(),
        "normalized_overlap": {
            "unit": "Distinct shared sentences after NFKC, case folding and whitespace collapse",
            "dev_test": len(normalized["dev"] & normalized["test"]),
            "train_dev": len(normalized["train"] & normalized["dev"]),
            "train_test": len(normalized["train"] & normalized["test"]),
        },
        "modes": {name: _summary(labels, flags[name], hits[name]) for name in flags},
    }
    if pipeline is not None:
        report["pipeline"] = _pipeline_summary(rows, pipeline)
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=("dev", "test"), default="dev")
    parser.add_argument("--data", type=Path, default=DEFAULT_DATA)
    parser.add_argument("--fetch", action="store_true", help="Fetch the pinned TSV only if missing")
    parser.add_argument("--save", type=Path, help="New JSON report path")
    args = parser.parse_args()
    from klaryon import filter_document, inspect_english
    from klaryon.quality import _AGREEMENT

    try:
        raw = load_data(args.data, fetch=args.fetch)
        report = evaluate(raw, args.split, _AGREEMENT.match, inspect_english,
                          pipeline=lambda text, mode: filter_document(text, mode=mode))
        report.update({
            "source": "ETS GUG, Heilman et al. (2014), https://aclanthology.org/P14-2029/",
            "license": "CC BY-NC-SA 4.0",
            "fixture_revision": COMMIT,
            "fixture_sha256": DIGEST,
            "interpretation": "Review flags per sentence and per rule by expert label. "
                              "1-2 combines rows also shown separately. 0/O excluded. "
                              "Label 3 means comprehensible. A flag need not identify a true error.",
        })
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
