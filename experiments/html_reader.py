"""Compare two HTML readers on identical JSONL input with all outputs checked."""

import argparse
from html.parser import HTMLParser
import json
from pathlib import Path
import platform
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter, process_time
from unittest.mock import patch

from klaryon import html, pipeline
from klaryon.benchmark import _read_page

from .compare import host_key, load_fixture, split_id
from .prepare import COMMIT, DEFAULT_FOLDER, DIGEST
from .throughput import _evidence


class _Standard(html._Blocks):
    """Use the same extraction callbacks with the built-in tag reader."""

    parse_starttag = HTMLParser.parse_starttag
    parse_endtag = HTMLParser.parse_endtag
    updatepos = HTMLParser.updatepos
    get_starttag_text = HTMLParser.get_starttag_text


def _trials(path: Path, root: Path, repeats: int, expected: int) -> dict:
    readers = {"standard": _Standard, "specialized": html._Blocks}
    policies = {"general": {}, "article": {"article_body": True}}
    first = {}
    results = {}
    for trial in range(repeats):
        # Give each reader the first turn half of the time with an even repeat count.
        for policy in reversed(policies) if trial % 2 else policies:
            times = results.setdefault(policy, {})
            order = list(readers)
            if (trial + (policy == "article")) % 2:
                order.reverse()
            for name in order:
                target = root / f"{policy}-{trial}-{name}"
                with patch.object(html, "_Blocks", readers[name]):
                    start, cpu = perf_counter(), process_time()
                    summary = pipeline.run(path, target, dedup="exact", **policies[policy])
                    wall, used = perf_counter() - start, process_time() - cpu
                evidence = _evidence(target, summary)
                if summary["documents"] != expected or evidence != first.setdefault(policy, evidence):
                    raise ValueError(f"Results differ for {policy} at trial {trial + 1}")
                record = times.setdefault(name, {"wall_seconds": [], "cpu_seconds": []})
                record["wall_seconds"].append(wall)
                record["cpu_seconds"].append(used)
    for policy in results.values():
        for record in policy.values():
            record["median_wall_seconds"] = median(record["wall_seconds"])
            record["median_cpu_seconds"] = median(record["cpu_seconds"])
    return results


def measure(folder: Path, repeats: int = 6, *, temp: Path = Path("work/temp")) -> dict:
    if type(repeats) is not int or repeats < 1:
        raise ValueError("Choose at least one repetition")
    truth, _ = load_fixture(folder)
    keys = [k for k in sorted(truth) if split_id(host_key(truth[k]["url"])) == "dev"]
    if len(keys) != 59:
        raise ValueError("Unexpected development split size")
    temp.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=temp, prefix="reader-") as scratch:
        root = Path(scratch)
        source = root / "articles.jsonl"
        with source.open("x", encoding="utf-8", newline="\n") as stream:
            for i, key in enumerate(keys):
                row = {"id": str(i), "html": _read_page(folder, key)}
                stream.write(json.dumps(row, ensure_ascii=False) + "\n")
        return {
            "fixture_revision": COMMIT, "fixture_sha256": DIGEST, "split": "dev",
            "python": platform.python_version(), "system": platform.system(), "repeats": repeats,
            "documents": len(keys), "jsonl_bytes": source.stat().st_size,
            "results": _trials(source, root, repeats, len(keys)),
        }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=DEFAULT_FOLDER)
    parser.add_argument("--repeats", type=int, default=6, help="Trials per reader and policy")
    args = parser.parse_args()
    try:
        report = measure(args.data, args.repeats)
    except (OSError, ValueError) as exc:
        parser.exit(1, f"Reader comparison failed. {exc}\n")
    print(json.dumps(report, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
