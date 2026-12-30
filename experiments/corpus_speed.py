"""Time the optional corpus index on synthetic documents without any web input."""

from argparse import ArgumentParser
from hashlib import file_digest
import json
from pathlib import Path
import platform
from random import Random
import sqlite3
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter

from klaryon.corpus import CorpusIndex

_GROUPS = ("distinct", "shared", "short", "long")


def _examples(group: str, scale: int) -> list[list[str]]:
    """Keep the amount of input comparable while changing length and reuse."""
    rng = Random(291114)
    terms = [f"word{i}" for i in range(6000)]
    phrases = [" ".join(rng.choices(terms, k=18)) + "." for _ in range(350)]
    if group == "distinct":
        return [[" ".join(rng.choices(terms, k=96)) + "."] for _ in range(scale)]
    if group == "shared":
        return [[" ".join(rng.choices(phrases, k=6))] for _ in range(scale)]
    if group == "short":
        return [[rng.choice(phrases)] for _ in range(scale * 5)]
    if group == "long":
        return [[*rng.choices(phrases, k=180), " ".join(rng.choices(terms, k=6200)) + "."]
                for _ in range(max(1, scale // 100))]
    raise ValueError("Unknown document group")


def _trial(records: list[list[str]]) -> tuple[dict, dict]:
    with TemporaryDirectory(prefix=".klaryon-corpus-") as tmp:
        path = Path(tmp)
        database = path / "index.sqlite"
        pending = path / "pending.jsonl"
        final = path / "final.jsonl"
        start = perf_counter()
        with CorpusIndex(database) as index, pending.open(
            "x+", encoding="utf-8", newline="\n"
        ) as rows, final.open("x+", encoding="utf-8", newline="\n") as out:
            for paragraphs in records:
                entry = {"written": True, "corpus": index.observe(paragraphs)}
                rows.write(json.dumps(entry, separators=(",", ":")) + "\n")
            rows.seek(0)
            middle = perf_counter()
            stats = index.finish_streams(rows, out)
            out.flush()
        end = perf_counter()
        if end <= start or stats["documents"] != len(records):
            raise ValueError("Invalid timing or document count")
        with final.open("rb") as stream:
            digest = file_digest(stream, "sha256")
        return {
            "seconds": end - start,
            "index_seconds": middle - start, "finish_seconds": end - middle,
            "database_bytes": database.stat().st_size,
        }, {"summary": stats, "audit": digest.digest()}


def measure(repeats: int, scale: int = 1000) -> dict:
    if repeats < 1 or scale < 1:
        raise ValueError("Choose a positive scale and repetition count")
    reference = {}
    trials = {name: [] for name in _GROUPS}
    for i in range(repeats):
        offset = i % len(_GROUPS)
        for name in _GROUPS[offset:] + _GROUPS[:offset]:
            timing, observed = _trial(_examples(name, scale))
            if reference.setdefault(name, observed) != observed:
                raise ValueError("Corpus audit changed between trials")
            trials[name].append(timing)
    results = {}
    for name, group in trials.items():
        counts = reference[name]["summary"]
        results[name] = {
            "documents": counts["documents"], "unique_phrases": counts["unique_phrases"],
            **{field: median(trial[field] for trial in group) for field in group[0]},
        }
    return {"python": platform.python_version(), "sqlite": sqlite3.sqlite_version,
            "repeats": repeats, "scale": scale, "results": results}


def main() -> None:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--scale", type=int, default=1000, help="Number of medium-length documents")
    args = parser.parse_args()
    try:
        print(json.dumps(measure(args.repeats, args.scale), indent=2))
    except (OSError, ValueError, sqlite3.Error) as exc:
        parser.exit(1, f"Corpus experiment failed: {exc}\n")


if __name__ == "__main__":
    main()
