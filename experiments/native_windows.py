"""Check the optional Rust five-word counter on bounded synthetic inputs."""

import ctypes as ct
import json
from pathlib import Path
import random
from statistics import median
import sys
from time import perf_counter_ns

_SEED = 4319
_MAX_ID = (1 << 64) - 1


def count_windows(words):
    """Reference count over unsigned word IDs. Zero separates sentences."""
    total, seen = 0, set()
    for i in range(len(words) - 4):
        window = tuple(words[i:i + 5])
        if 0 not in window:
            total += 1
            seen.add(window)
    return total, len(seen)


def _library():
    project = Path(__file__).resolve().parents[1]
    if sys.platform == "win32":
        name = "klaryon_phrase_windows.dll"
    elif sys.platform == "darwin":
        name = "libklaryon_phrase_windows.dylib"
    else:
        name = "libklaryon_phrase_windows.so"
    path = project / "native" / "phrase_windows" / "target" / "release" / name
    if not path.is_file() or path.resolve() != path:
        raise FileNotFoundError("Expected a local release build under native/phrase_windows/target/release")
    return ct.CDLL(str(path))


def _load():
    function = _library().klaryon_windows_v1
    out = ct.POINTER(ct.c_size_t)
    function.argtypes = [ct.POINTER(ct.c_uint64), ct.c_size_t, out, out]
    function.restype = ct.c_int32
    return function


def _pack(words):
    return (ct.c_uint64 * len(words))(*words)


def _call(function, packed):
    total, distinct = ct.c_size_t(), ct.c_size_t()
    status = function(packed, len(packed), ct.pointer(total), ct.pointer(distinct))
    if status != 0:
        raise RuntimeError(f"Native counter returned status {status}")
    return total.value, distinct.value


def _examples():
    yield from ([], [0] * 9, [1, 2, 3, 4], [1, 2, 3, 4, 5], [7] * 50,
                [1, 2, 3, 4, 0, 5, 6, 7, 8], [1, 2, 3, 4, 5, 0, 0] * 3,
                [1, 2, 3, 4, _MAX_ID, 0, 1, 2, 3, 4, (1 << 32) - 1])
    rng = random.Random(_SEED)
    for i in range(96):
        n = rng.randrange(512)
        if i % 2:
            yield [rng.randrange(5) for _ in range(n)]
        else:
            yield [rng.getrandbits(64) if rng.randrange(9) else 0 for _ in range(n)]


def _verify(function):
    cases = ids = occurrences = 0
    for words in _examples():
        expected = count_windows(words)
        if _call(function, _pack(words)) != expected:
            raise RuntimeError(f"Native mismatch on synthetic case {cases}")
        cases += 1
        ids += len(words)
        occurrences += expected[0]
    return {"cases": cases, "ids": ids, "windows": occurrences}


def _timing(function):
    rng = random.Random(_SEED)
    words = [rng.randrange(1, 1025) if i % 29 else 0 for i in range(8192)] * 2
    packed = _pack(words)
    expected = count_windows(words)
    tasks = {
        "python": lambda: count_windows(words),
        "native_prepacked": lambda: _call(function, packed),
        "native_with_packing": lambda: _call(function, _pack(words)),
    }
    times = {name: [] for name in tasks}
    names = list(tasks)
    for trial in range(6):
        offset = trial % len(names)
        for name in names[offset:] + names[:offset]:
            start = perf_counter_ns()
            result = tasks[name]()
            elapsed = perf_counter_ns() - start
            if result != expected:
                raise RuntimeError(f"Count mismatch during {name} timing")
            times[name].append(elapsed)
    return {"ids": len(words), "trials": 6,
            "median_ns": {name: median(samples) for name, samples in times.items()}}


def main():
    try:
        function = _load()
        report = {"scope": "Synthetic five-word windows over preassigned IDs. "
                           "Excludes text processing, SQLite and file I/O.",
                  "seed": _SEED, "parity": _verify(function), "timing": _timing(function)}
    except (OSError, AttributeError, RuntimeError, ct.ArgumentError) as exc:
        raise SystemExit(f"Comparison failed: {exc}") from None
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
