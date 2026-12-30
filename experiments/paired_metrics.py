"""Paired page and cluster bootstrap for the four-word extraction benchmark.

Pass anonymous counts from the same pages, in a fixed order. Each difference
is candidate minus baseline on the same resample. All values are fractions.
Multiply an interval for a difference by 100 to obtain percentage points.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from math import floor
from random import Random

from klaryon.benchmark import _PageScore, _harmonic, _summarize


@dataclass(frozen=True, slots=True)
class Counts:
    """Multiset overlap, output size in windows and exact word equality."""

    matched: int
    produced: int
    exact: bool

    def score(self, reference: int) -> _PageScore:
        if (any(type(v) is not int or v < 0 for v in (reference, self.matched, self.produced))
                or type(self.exact) is not bool or self.matched > min(reference, self.produced)
                or (self.exact and self.matched != max(reference, self.produced))):
            raise ValueError("Inconsistent window counts")
        p = self.matched / self.produced if self.produced else None
        r = self.matched / reference if reference else None
        return _PageScore(p, r, self.exact, 0.0)


@dataclass(frozen=True, slots=True)
class Pair:
    reference: int
    candidate: Counts
    baseline: Counts
    cluster: int


def _quantile(ordered: list[float], probability: float) -> float:
    """Linear interpolation between adjacent order statistics (type 7)."""
    where = (len(ordered) - 1) * probability
    left = floor(where)
    a = ordered[left]
    return a + (ordered[min(left + 1, len(ordered) - 1)] - a) * (where - left)


def _metrics(scores: list[_PageScore]) -> dict[str, float]:
    values = _summarize(scores)
    p, r = values["precision"], values["recall"]
    # In the primary benchmark, precision on an empty prediction is undefined.
    # Report the conservative alternative too, keeping every page in the mean.
    zero = p * ((len(scores) - values["empty_predictions"]) / len(scores))
    return {"precision": p, "recall": r, "f1": values["f1"],
            "zero_precision": zero, "zero_f1": _harmonic(zero, r), "exact": values["accuracy"]}


def _estimate(rows: list[tuple[_PageScore, _PageScore]]) -> dict[str, dict[str, float]]:
    candidate = _metrics([a for a, _ in rows])
    baseline = _metrics([b for _, b in rows])
    delta = {k: candidate[k] - baseline[k] for k in candidate}
    return {"candidate": candidate, "baseline": baseline, "difference": delta}


def paired_summary(pairs: Sequence[Pair], *, seed: int, draws: int = 1000, clustered: bool = False) -> dict:
    """Estimate 95% percentile intervals, resampling matched pages or entire clusters.

    Draw N units with replacement from the original N. Clusters are numbered in
    order of first occurrence. Keep every page in a sampled cluster, including
    copies when a cluster is drawn again. Recompute both macro means and their
    harmonic mean on each draw. Do not average page F1 or subtract endpoints.
    """
    if not pairs or type(draws) is not int or draws < 1 or type(seed) is not int:
        raise ValueError("Expected pairs, a positive number of draws and an integer seed")
    units = defaultdict(list)
    records = []
    for i, pair in enumerate(pairs):
        if type(pair.cluster) is not int:
            raise ValueError("Cluster IDs must be integers")
        row = pair.candidate.score(pair.reference), pair.baseline.score(pair.reference)
        records.append(row)
        units[pair.cluster if clustered else i].append(row)
    population = list(units.values())
    result = _estimate(records)
    samples = {(method, metric): [] for method, metrics in result.items() for metric in metrics}
    random = Random(seed)
    for _ in range(draws):
        batch = [row for _ in population for row in random.choice(population)]
        for method, metrics in _estimate(batch).items():
            for name, value in metrics.items():
                samples[method, name].append(value)
    intervals = {}
    for (method, metric), values in samples.items():
        values.sort()
        intervals.setdefault(method, {})[metric] = [_quantile(values, 0.025), _quantile(values, 0.975)]
    return {
        "pages": len(records), "units": len(population), "clustered": clustered, "draws": draws,
        "seed": seed, "estimates": result, "intervals": intervals,
        "empty": {"candidate": sum(not p.candidate.produced for p in pairs),
                  "baseline": sum(not p.baseline.produced for p in pairs)},
    }
