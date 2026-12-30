"""Compare both policies on a deterministic, hostname-disjoint sample."""

import argparse
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path
import random
from statistics import fmean
from urllib.parse import urlsplit

from klaryon import filter_document
from klaryon.benchmark import evaluate, score_pairs

from .prepare import COMMIT, DEFAULT_FOLDER, DIGEST


def host_key(url: str) -> str:
    hostname = urlsplit(url).hostname
    if not hostname:
        raise ValueError("The reference entry has no host")
    return sha256(hostname.removeprefix("www.").encode()).hexdigest()


def split_id(key: str) -> str:
    return "dev" if int(key, 16) % 3 == 0 else "test"


def _interval(records: list[dict], hosts: dict[str, str], *,
              before: str = "baseline", after: str = "combined") -> dict:
    """Paired page-level change. Resample whole hosts, not individual pages."""
    groups = defaultdict(list)
    for row in records:
        groups[hosts[row["id"]]].append(row["f1"][after] - row["f1"][before])
    samples = list(groups.values())
    rng = random.Random(4831)
    draws = sorted(fmean(delta for group in rng.choices(samples, k=len(samples))
                         for delta in group) for _ in range(2000))
    return {"mean": fmean(x for group in samples for x in group),
            "lower_95": draws[49], "upper_95": draws[1949]}


def load_fixture(folder: Path) -> tuple[dict, dict]:
    """Verify every member before using the web pages or archived outputs."""
    truth_path = folder / "ground-truth.json"
    cached_path = folder / "trafilatura.json"
    truth = json.loads(truth_path.read_bytes())
    cached = json.loads(cached_path.read_bytes())
    if set(truth) != set(cached["output"]) or len(truth) != 181:
        raise ValueError("Expected the pinned page set. Run python -m experiments.prepare")
    # Fail closed on local edits to the pinned fixture, including cached predictions.
    inputs = {f"html/{key}.html.gz": folder / "html" / f"{key}.html.gz" for key in truth}
    inputs.update({"ground-truth.json": truth_path, "output/trafilatura.json": cached_path,
                   "LICENSE": folder / "LICENSE"})
    digest = sha256()
    for name, path in sorted(inputs.items()):
        digest.update(name.encode() + b"\0" + sha256(path.read_bytes()).digest())
    if digest.hexdigest() != DIGEST:
        raise ValueError("Fixture digest mismatch")
    return truth, cached


def compare(folder: Path, split: str) -> dict:
    truth, cached = load_fixture(folder)
    hosts = {key: host_key(row["url"]) for key, row in truth.items()}
    ids = {k for k, h in hosts.items() if split == "all" or split_id(h) == split}
    result = evaluate(
        folder,
        {m: lambda html, mode=m: filter_document(html, input_format="html", mode=mode).text
         for m in ("baseline", "combined")},
        record_ids=ids,
    )
    reference = score_pairs([(truth[k]["articleBody"], cached["output"][k]["articleBody"])
                             for k in sorted(ids)])
    result.update({
        "fixture_revision": COMMIT, "split": split, "hosts": len({hosts[k] for k in ids}),
        "archived_reference": {"name": "Trafilatura", "version": cached["version"], **reference},
        "mean_page_f1_gain": _interval(result["records"], hosts),
    })
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=DEFAULT_FOLDER)
    parser.add_argument("--split", choices=("dev", "test", "all"), default="dev")
    parser.add_argument("--save", type=Path, help="New JSON report path")
    args = parser.parse_args()
    result = compare(args.data, args.split)
    if args.save:
        args.save.parent.mkdir(parents=True, exist_ok=True)
        with args.save.open("x", encoding="utf-8") as out:
            json.dump(result, out, indent=2)
            out.write("\n")
    result.pop("records")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
