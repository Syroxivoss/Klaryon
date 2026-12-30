"""Measure complete offline JSONL runs on the pinned web test split."""

import argparse
import hashlib
import json
from pathlib import Path
import platform
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter

from klaryon import pipeline
from klaryon.benchmark import _read_page

from .compare import host_key, load_fixture, split_id
from .prepare import COMMIT, DEFAULT_FOLDER, DIGEST

_POLICIES = {
    "combined": {"mode": "combined", "dedup": "exact"},
    "full": {"mode": "english", "dedup": "exact", "review_repeats": True,
             "audit_coherence": True, "audit_density": True},
}
_COUNTS = ("documents", "written", "clean_characters", "source_characters", "empty_after_filter")
_EXPECTED = 122


def _prepare_inputs(folder: Path, scratch: Path) -> dict:
    truth, _ = load_fixture(folder)
    keys = [k for k in sorted(truth) if split_id(host_key(truth[k]["url"])) == "test"]
    if len(keys) != _EXPECTED:
        raise ValueError("Unexpected test split size")
    sizes = {}
    for kind in ("html", "text"):
        path = scratch / f"{kind}.jsonl"
        payload = 0
        with path.open("x", encoding="utf-8", newline="\n") as stream:
            for key in keys:
                value = _read_page(folder, key) if kind == "html" else truth[key]["articleBody"]
                payload += len(value.encode("utf-8"))
                record = {"id": key, kind: value}
                stream.write(json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n")
        sizes[kind] = {"jsonl_bytes": path.stat().st_size, "payload_bytes": payload}
    return sizes


def _evidence(destination: Path, report: dict) -> tuple:
    """Check reproducibility after timing. Keep output digests out of the report."""
    digests = []
    for name in ("clean.jsonl", "review.jsonl", "audit.jsonl"):
        with (destination / name).open("rb") as stream:
            digests.append(hashlib.file_digest(stream, "sha256").digest())
    return {k: v for k, v in report.items() if k != "processing_seconds"}, digests


def measure(folder: Path, repeats: int = 3, *, temp: Path = Path("work/temp"),
            include_corpus: bool = False, include_audits: bool = False,
            compare_workers: int | None = None) -> dict:
    """Rotate the cases, creating a fresh output directory and index per trial."""
    if repeats < 1:
        raise ValueError("At least one repetition is required")
    if compare_workers is not None and (type(compare_workers) is not int
                                        or not 2 <= compare_workers <= pipeline.MAX_WORKERS):
        raise ValueError(f"Choose 2 to {pipeline.MAX_WORKERS} comparison workers")
    temp.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=temp, prefix="throughput-") as root:
        scratch = Path(root)
        inputs = _prepare_inputs(folder, scratch)
        policies = dict(_POLICIES)
        if include_corpus:
            policies["corpus_audit"] = {**policies["combined"], "audit_corpus": True}
        if include_audits:
            policies["near_audit"] = {**policies["combined"], "audit_near": True}
            policies["all_audits"] = {
                **policies["full"], "audit_corpus": True, "audit_near": True,
                "audit_information": True, "review_noise": True,
            }
        cases = [(kind, name) for name in policies for kind in inputs]
        paired = {}
        if compare_workers is not None:
            policies["article_body"] = {**policies["combined"], "article_body": True}
            cases.append(("html", "article_body"))
            for kind, name in cases.copy():
                parallel = f"{name}_{compare_workers}_workers"
                policies[parallel] = {**policies[name], "workers": compare_workers}
                paired[parallel] = name
                cases.append((kind, parallel))
        times = {case: [] for case in cases}
        counts = {}
        evidence = {}
        for trial in range(repeats):
            offset = trial % len(cases)
            for kind, name in cases[offset:] + cases[:offset]:
                source = scratch / f"{kind}.jsonl"
                destination = scratch / f"{trial}-{kind}-{name}"
                start = perf_counter()
                report = pipeline.run(source, destination, **policies[name])
                seconds = perf_counter() - start
                if seconds <= 0:
                    raise ValueError("Nonpositive elapsed time")
                case = kind, name
                current = {key: report[key] for key in _COUNTS}
                reference = paired.get(name, name)
                if reference == "corpus_audit":
                    current["corpus"] = report["corpus"]
                if current["documents"] != _EXPECTED or counts.setdefault(case, current) != current:
                    raise ValueError(f"Unexpected or inconsistent counts for {kind} {name}")
                if include_audits or paired:
                    check = _evidence(destination, report)
                    if evidence.setdefault((kind, reference), check) != check:
                        raise ValueError(f"Output changed for {kind} {name}")
                times[case].append(seconds)

    results = {kind: {} for kind in inputs}
    for (kind, name), durations in times.items():
        elapsed = median(durations)
        results[kind][name] = {
            **counts[kind, name], "trial_seconds": durations, "median_seconds": elapsed,
            "documents_per_second": _EXPECTED / elapsed,
            "mb_per_second": inputs[kind]["jsonl_bytes"] / 1_000_000 / elapsed,
        }
    scope = (f"Compared one process with {compare_workers} workers. Output digests and stable "
             "summaries matched across each pair. " if paired else "One local process. ")
    return {
        "fixture_revision": COMMIT, "fixture_sha256": DIGEST, "split": "test",
        "python": platform.python_version(), "system": platform.system(), "repeats": repeats,
        "inputs": inputs, "policies": policies, "results": results,
        "interpretation": scope + "Timing covers pipeline.run including input, "
                          "filtering, indexing, audit and output. Fixture verification, "
                          "decompression and JSONL creation are excluded. Text uses reference "
                          "article bodies. Rates use median wall time and decimal JSONL MB. "
                          "Trial order rotates one place per round. File caches may be warm.",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=DEFAULT_FOLDER)
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--include-corpus", action="store_true",
                        help="Also time the corpus audit and check its aggregate counts")
    parser.add_argument("--include-audits", action="store_true",
                        help="Time near and combined audits and compare outputs across trials")
    parser.add_argument("--compare-workers", type=int,
                        help="Also time parallel runs and verify parity with the serial outputs")
    parser.add_argument("--save", type=Path, help="New aggregate JSON path")
    args = parser.parse_args()
    try:
        if args.save and (args.save.exists() or args.save.is_symlink()):
            raise FileExistsError("Choose a new report file")
        output = json.dumps(measure(args.data, args.repeats, include_corpus=args.include_corpus,
                                   include_audits=args.include_audits, compare_workers=args.compare_workers),
                            indent=2, allow_nan=False)
        if args.save:
            args.save.parent.mkdir(parents=True, exist_ok=True)
            with args.save.open("x", encoding="utf-8") as out:
                out.write(output + "\n")
        print(output)
    except (OSError, ValueError) as exc:
        parser.exit(1, f"Measurement failed: {exc}\n")


if __name__ == "__main__":
    main()
