"""Time document matching on deterministic groups of synthetic revisions."""

from argparse import ArgumentParser
from collections import Counter
import json
import platform
from random import Random
from statistics import median
from time import perf_counter

from klaryon.dedup import Deduplicator

from .near_matching import _END, _INTRO

_SCENARIOS = ("distinct", "revision", "single", "two")
_WORDS = ("western", "eastern", "northern", "southern", "middle", "left",
          "right", "simple", "careful", "annual", "weekly")


def _records(scenario: str, groups: int = 20, copies: int = 24) -> list[str]:
    """Generate the same base groups for every run of a scenario."""
    rng = Random(15931)
    base = (_INTRO + " " + _END).split()
    records = []
    for _ in range(groups):
        body = []
        for _ in range(6):
            words = base.copy()
            for k in range(3, len(words), 9):
                words[k] = rng.choice(_WORDS)
            body.extend(words)
        for j in range(copies):
            words = body.copy()
            if scenario == "distinct":
                rng.shuffle(words)
            elif scenario == "single":
                words[37 + j] = f"entry{j}"
            elif scenario == "two":
                words[51 + j] = f"word{j}"
                words[7 + j] = f"record{j}"
            elif scenario == "revision":
                words[37] = f"entry{j}"
            else:
                raise ValueError("Unknown scenario")
            records.append(" ".join(words))
    return records


def _trial(records: list[str]) -> tuple[float, list]:
    start = perf_counter()
    with Deduplicator(near=True, audit_near=True) as index:
        decisions = [index.assess(str(i), text) for i, text in enumerate(records)]
    elapsed = perf_counter() - start
    if elapsed <= 0:
        raise ValueError("Nonpositive elapsed time")
    return elapsed, decisions


def measure(repeats: int) -> dict:
    if repeats < 1:
        raise ValueError("At least one repetition is required")
    inputs = {name: _records(name) for name in _SCENARIOS}
    times = {name: [] for name in inputs}
    reference = {}
    for i in range(repeats):
        offset = i % len(inputs)
        for name in _SCENARIOS[offset:] + _SCENARIOS[:offset]:
            elapsed, decisions = _trial(inputs[name])
            if reference.setdefault(name, decisions) != decisions:
                raise ValueError("Inconsistent decisions across trials")
            times[name].append(elapsed)

    results = {}
    for name, decisions in reference.items():
        reasons = Counter(hit.reason for _, hit in decisions if hit)
        results[name] = {
            "documents": len(decisions),
            "duplicates": sum(dup is not None for dup, _ in decisions),
            "candidates": reasons.total(), "reasons": dict(reasons),
            "trial_seconds": times[name], "median_seconds": median(times[name]),
        }
    return {"python": platform.python_version(), "system": platform.system(),
            "scope": "In-memory SQLite, near matching with audit, synthetic inputs only.",
            "results": results}


def main() -> None:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--repeats", type=int, default=3)
    args = parser.parse_args()
    try:
        print(json.dumps(measure(args.repeats), indent=2, allow_nan=False))
    except ValueError as exc:
        parser.exit(1, f"Measurement failed: {exc}\n")


if __name__ == "__main__":
    main()
