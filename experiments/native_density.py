"""Compare the Python and optional Rust counters on complete documents."""

from argparse import ArgumentParser
from array import array
import ctypes as ct
import json
from pathlib import Path
from random import Random
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter
from unittest.mock import patch

from klaryon import pipeline
from klaryon.density import Density, _MAX_CHARS, _counts, _measure, inspect_density, word_runs
from klaryon.integrity import stable_summary
from klaryon.records import records

from .native_windows import _library


class _Counts(ct.Structure):
    _fields_ = [(name, ct.c_uint64) for name in
                ("words", "trigrams", "unique_trigrams", "distinct_sum")]


def _load():
    function = _library().klaryon_density_v1
    function.argtypes = [ct.POINTER(ct.c_uint32), ct.c_size_t, ct.POINTER(_Counts)]
    function.restype = ct.c_int32
    return function


def _encode(text: str) -> array:
    """Assign consecutive local IDs to the reference scanner's word strings."""
    ids = array("I")
    if ids.itemsize != ct.sizeof(ct.c_uint32):
        raise RuntimeError("Expected 32-bit unsigned array elements")
    vocabulary = {}
    for run in word_runs(text):
        for word in run:
            ids.append(vocabulary.setdefault(word, len(vocabulary) + 1))
        if ids and ids[-1]:
            ids.append(0)
    return ids


class NativeDensity:
    """Explicitly loaded document counter. Keep all text parsing in Python."""

    def __init__(self, function=None):
        self.function = _load() if function is None else function

    def counts(self, text: str) -> tuple[int, int, int, int]:
        if len(text) > _MAX_CHARS:
            raise ValueError("Input exceeds the document density limit")
        ids = _encode(text)
        data = (ct.c_uint32 * len(ids)).from_buffer(ids)
        output = _Counts()
        status = self.function(data, len(ids), ct.pointer(output))
        if status:
            raise RuntimeError(f"Native density counter returned status {status}")
        return output.words, output.trigrams, output.unique_trigrams, output.distinct_sum

    def __call__(self, text: str) -> Density:
        return _measure(text, self.counts)


def _examples():
    yield from ("", "  ", "!", "One.", "a b c. A b c!", "Longer words\nstart again here.",
                "İstanbul Cafe\u0301 Straße can't can’t 2026.\nCafé 世界。", "z" * (_MAX_CHARS + 1))
    rng = Random(81923)
    for i in range(128):
        pool = [f"test{j}" for j in range(1 + i * 2)]
        words = rng.choices(pool, k=i * 5)
        step = 1 + i % 21
        yield ". ".join(" ".join(words[k:k + step]) for k in range(0, len(words), step))


def verify(counter: NativeDensity) -> int:
    cases = 0
    for text in _examples():
        if len(text) <= _MAX_CHARS and counter.counts(text) != _counts(text):
            raise RuntimeError(f"Different counts in case {cases}")
        if counter(text) != inspect_density(text):
            raise RuntimeError(f"Different density in case {cases}")
        cases += 1
    return cases


def _compare(tasks: dict, repeats: int) -> dict:
    timings = {name: [] for name in tasks}
    sentinel = object()
    reference = sentinel
    for trial in range(repeats):
        for name in list(tasks)[::(-1 if trial % 2 else 1)]:
            start = perf_counter()
            result = tasks[name]()
            elapsed = perf_counter() - start
            if reference is sentinel:
                reference = result
            if result != reference:
                raise RuntimeError("Density experiment produced different outputs")
            timings[name].append(elapsed)
    return {name: median(values) for name, values in timings.items()}


def _pipeline_trial(source: Path, root: Path, inspect) -> tuple:
    # This single-process experiment swaps only the measurement callback.
    # The filter, serialization, integrity checks and file handling stay active.
    with TemporaryDirectory(dir=root) as temp, patch.object(pipeline, "inspect_density", inspect):
        output = Path(temp) / "run"
        report = pipeline.run(source, output, audit_density=True, article_body=source.stem == "html")
        return stable_summary(report), report["integrity"]


def measure(counter: NativeDensity, data: Path, repeats: int) -> dict:
    """Use only a previously prepared local fixture and report aggregate timings."""
    from .throughput import _prepare_inputs

    if repeats < 1:
        raise ValueError("At least one repetition is required")
    with TemporaryDirectory(prefix=".klaryon-density-") as temp:
        root = Path(temp)
        _prepare_inputs(data, root)
        docs = [text for _, _, text in records(root / "text.jsonl")]
        engines = {"python": inspect_density, "native": counter}
        timings = {"document_density": _compare({
            name: lambda fn=fn: [fn(text) for text in docs] for name, fn in engines.items()
        }, repeats)}
        for kind in ("text", "html"):
            path = root / f"{kind}.jsonl"
            timings[kind + "_pipeline"] = _compare({
                name: lambda fn=fn: _pipeline_trial(path, root, fn)
                for name, fn in engines.items()
            }, repeats)
        return {"documents": len(docs), "trials": repeats, "median_seconds": timings}


def main() -> None:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, help="Also compare a prepared local article fixture")
    parser.add_argument("--repeats", type=int, default=4, help="Timing repetitions with --data")
    args = parser.parse_args()
    if args.repeats < 1:
        parser.error("--repeats must be positive")
    try:
        native = NativeDensity()
        result = {"cases": verify(native)}
        if args.data:
            result["local"] = measure(native, args.data, args.repeats)
        print(json.dumps(result, indent=2))
    except (AttributeError, OSError, RuntimeError, ValueError, ct.ArgumentError) as exc:
        parser.exit(1, f"Density comparison failed: {exc}\n")


if __name__ == "__main__":
    main()
