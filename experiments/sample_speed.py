"""Time blind sample selection with independent and shared parsing on a local file."""

import argparse
import json
from pathlib import Path
import platform
from statistics import median
from time import perf_counter, process_time
from unittest.mock import patch

from klaryon import filter_document, samples
from klaryon.records import sourced_records


def _separate(source: str, kind: str) -> tuple:
    return tuple(
        filter_document(source, input_format=kind, **options).decisions
        for options in ({"mode": "baseline"}, {}, {"article_body": True})
    )


def measure(source: Path, repeats: int = 6) -> dict:
    """Verify every decision first. Include input, masking, selection and shuffling in the timings."""
    if type(repeats) is not int or repeats < 1:
        raise ValueError("Choose at least one repetition")
    records = blocks = 0
    for records, (_, kind, text, _) in enumerate(sourced_records(source), 1):
        reference = _separate(text, kind)
        if reference != samples.comparison_decisions(text, kind):
            raise ValueError(f"Decisions differ at record {records}")
        blocks += len(reference[0])
        del reference
    if not records:
        raise ValueError("Expected at least one document")

    first = None
    results = {}
    methods = {"separate": _separate, "shared": samples.comparison_decisions}
    for trial in range(repeats):
        for name in reversed(methods) if trial % 2 else methods:
            with patch.object(samples, "comparison_decisions", methods[name]):
                start, cpu = perf_counter(), process_time()
                draw = samples._sample(source, size=300, disagreements=100, seed=115)
                wall, used = perf_counter() - start, process_time() - cpu
            summary = draw.summary()
            if first is None:
                first = summary
            if summary != first or summary["population"]["documents"] != records:
                raise ValueError(f"Sample differs at trial {trial + 1}")
            item = results.setdefault(name, {"wall_seconds": [], "cpu_seconds": []})
            item["wall_seconds"].append(wall)
            item["cpu_seconds"].append(used)
            del draw
    for item in results.values():
        item["median_wall_seconds"] = median(item["wall_seconds"])
        item["median_cpu_seconds"] = median(item["cpu_seconds"])
    return {
        "documents": records, "parsed_blocks": blocks, "population": first["population"],
        "random": first["random"], "disagreements": first["disagreements"],
        "repeats": repeats, "python": platform.python_version(), "system": platform.system(),
        "results": results,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--repeats", type=int, default=6, help="Trials per method")
    args = parser.parse_args()
    try:
        result = measure(args.source, args.repeats)
    except (OSError, ValueError) as exc:
        parser.exit(1, f"Sample comparison failed. {exc}\n")
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
