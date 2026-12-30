"""Local article-body extraction benchmark. No web requests or model weights.

Scoring convention: github.com/scrapinghub/article-extraction-benchmark
at 4a3bc979 (evaluate.py). Predictions and references never enter the report.
"""

from __future__ import annotations

import gzip
import json
import math
import re
import statistics
import zlib
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from time import perf_counter

_WORDS = re.compile(r"\w+")
_ID = re.compile(r"[A-Za-z0-9_-]{1,128}")
_MAX_PAGE_BYTES = 16 * 1024 * 1024


def _windows(words: list[str]) -> Counter[tuple[str, ...]]:
    """Count consecutive four-word sequences, preserving case and multiplicity."""
    if len(words) < 4:
        return Counter([tuple(words)]) if words else Counter()
    return Counter(tuple(words[i:i + 4]) for i in range(len(words) - 3))


def _harmonic(p: float, r: float) -> float:
    return 2 * p * r / (p + r) if p + r else 0.0


@dataclass(frozen=True)
class _PageScore:
    precision: float | None
    recall: float | None
    exact: bool
    seconds: float

    @property
    def f1(self) -> float:
        if self.precision is None and self.recall is None:
            return 1.0  # Identical empty token streams.
        return _harmonic(self.precision or 0.0, self.recall or 0.0)


def _score(reference: list[str], predicted: str, seconds: float) -> _PageScore:
    words = _WORDS.findall(predicted)
    expected, actual = _windows(reference), _windows(words)
    overlap = (expected & actual).total()
    return _PageScore(
        overlap / actual.total() if actual else None,
        overlap / expected.total() if expected else None,
        words == reference,
        seconds,
    )


def score_pairs(pairs: list[tuple[str, str]]) -> dict[str, float]:
    """Aggregate (expected body, predicted body) pairs using the same rubric."""
    if not pairs:
        raise ValueError("At least one pair is required")
    summary = _summarize([
        _score(_WORDS.findall(expected), predicted, 0.0)
        for expected, predicted in pairs
    ])
    return {key: summary[key] for key in ("precision", "recall", "f1", "accuracy")}


def _summarize(scores: list[_PageScore]) -> dict:
    # The upstream benchmark excludes pages with a zero denominator from each
    # respective mean. Compute F1 from those means, not as mean(page F1).
    p = [s.precision for s in scores if s.precision is not None]
    r = [s.recall for s in scores if s.recall is not None]
    precision = statistics.fmean(p) if p else 0.0
    recall = statistics.fmean(r) if r else 0.0
    seconds = math.fsum(s.seconds for s in scores)
    return {
        "precision": precision,
        "recall": recall,
        "f1": _harmonic(precision, recall),
        "accuracy": statistics.fmean(s.exact for s in scores),
        "empty_predictions": len(scores) - len(p),
        "seconds": seconds,
        "pages_per_second": len(scores) / seconds if seconds else 0.0,
    }


def _unique_keys(items: list[tuple[str, object]]) -> dict:
    result = dict(items)
    if len(items) != len(result):
        raise ValueError("Duplicate key in ground-truth.json")
    return result


def _read_page(folder: Path, key: str) -> str:
    path = folder / "html" / f"{key}.html.gz"
    try:
        with gzip.open(path, "rb") as stream:
            raw = stream.read(_MAX_PAGE_BYTES + 1)
        if len(raw) > _MAX_PAGE_BYTES:
            raise ValueError(f"Page {key} exceeds the decompressed size limit")
        return raw.decode("utf-8")
    except (OSError, EOFError, UnicodeError, zlib.error) as exc:
        raise ValueError(f"Cannot read UTF-8 gzip page {key}") from exc


def evaluate(
    folder: Path,
    modes: dict[str, Callable[[str], str]],
    *,
    record_ids: set[str] | None = None,
) -> dict:
    """Compare each named extractor with the first, using the same saved HTML.

    Each extractor receives only one HTML string at a time. Timing excludes
    reading, decompression and scoring. An extractor failure aborts the run
    rather than silently dropping a difficult page from one side.
    """
    if not modes or any(
        not isinstance(name, str) or not name.strip() or not callable(fn)
        for name, fn in modes.items()
    ):
        raise ValueError("Expected at least one named callable extractor")
    folder = Path(folder)
    truth = json.loads(
        (folder / "ground-truth.json").read_text(encoding="utf-8-sig"),
        object_pairs_hook=_unique_keys,
    )
    if not isinstance(truth, dict) or not truth:
        raise ValueError("Expected a nonempty ground-truth.json object")
    if record_ids is not None:
        if not record_ids or not record_ids.issubset(truth.keys()):
            raise ValueError("Expected a nonempty subset of the reference IDs")
        truth = {key: truth[key] for key in record_ids}
    scores: dict[str, list[_PageScore]] = {name: [] for name in modes}
    records = []
    for key, entry in sorted(truth.items()):
        if not _ID.fullmatch(key):
            raise ValueError("Invalid page identifier in ground-truth.json")
        if not isinstance(entry, dict) or not isinstance(entry.get("articleBody"), str):
            raise ValueError(f"Missing or invalid articleBody for page {key}")
        html = _read_page(folder, key)
        words = _WORDS.findall(entry["articleBody"])
        page_f1 = {}
        for name, extract in modes.items():
            start = perf_counter()
            try:
                output = extract(html)
            except Exception as exc:
                raise ValueError(f"Extractor {name} failed on page {key}") from exc
            seconds = perf_counter() - start
            if not isinstance(output, str):
                raise TypeError(f"Extractor {name} must return text for page {key}")
            score = _score(words, output, seconds)
            scores[name].append(score)
            page_f1[name] = score.f1
        records.append({"id": key, "f1": page_f1})

    summary = {name: _summarize(values) for name, values in scores.items()}
    baseline = next(iter(modes))
    comparisons = []
    for name in list(modes)[1:]:
        deltas = [row["f1"][name] - row["f1"][baseline] for row in records]
        comparisons.append({
            "mode": name,
            "baseline": baseline,
            "wins": sum(x > 1e-12 for x in deltas),
            "ties": sum(abs(x) <= 1e-12 for x in deltas),
            "losses": sum(x < -1e-12 for x in deltas),
            "delta_f1": summary[name]["f1"] - summary[baseline]["f1"],
        })
    return {
        "pages": len(records),
        "modes": summary,
        "comparisons": comparisons,
        "records": records,
    }
