"""Compare optional body selection with the default on a verified local split."""

from argparse import ArgumentParser
from collections import Counter
from dataclasses import replace
import json
from pathlib import Path

from klaryon import Result, filter_document
from klaryon.benchmark import evaluate

from .compare import _interval, host_key, load_fixture, split_id
from .prepare import COMMIT, DEFAULT_FOLDER, DIGEST


def _changes(before: Result, after: Result, transitions: dict[str, Counter]) -> None:
    """Account for every move into or out of the retained text."""
    for left, right in zip(before.decisions, after.decisions, strict=True):
        block = replace(right.block, article=None)
        if (left.block.region == "form" and block.region == "article"
                and "article_in_page_form" in right.evidence):
            block = replace(block, region="form")
        if left.block != block or left.masks != right.masks:
            raise ValueError("Extraction or masking changed between policies")
        if left.action == right.action or "keep" not in (left.action, right.action):
            continue
        action = f"{left.action}_to_{right.action}"
        reasons = right.reasons if left.action == "keep" else left.reasons
        transitions.setdefault(action, Counter())[reasons[0]] += 1


def compare(folder: Path, split: str) -> dict:
    if split not in {"dev", "test"}:
        raise ValueError("Select dev or test")
    truth, _ = load_fixture(folder)
    hosts = {k: host_key(row["url"]) for k, row in truth.items()}
    ids = {k for k, host in hosts.items() if split_id(host) == split}
    transitions = {}
    previous = None
    changed = 0

    def combined(html: str) -> str:
        nonlocal previous
        previous = filter_document(html, input_format="html")
        return previous.text

    def selected(html: str) -> str:
        nonlocal previous, changed
        if previous is None:
            raise ValueError("Missing paired extraction")
        current = filter_document(html, input_format="html", article_body=True)
        _changes(previous, current, transitions)
        text = current.text
        changed += previous.text != text
        previous = None
        return text

    report = evaluate(folder, {"combined": combined, "article_body": selected}, record_ids=ids)
    records = report.pop("records")
    for metrics in report["modes"].values():
        # Time would also include the cross-check in the second extractor.
        del metrics["seconds"], metrics["pages_per_second"]
    report.update({
        "fixture_revision": COMMIT, "fixture_sha256": DIGEST,
        "split": split, "hosts": len({hosts[k] for k in ids}), "changed_pages": changed,
        "transitions": {k: dict(sorted(v.items())) for k, v in sorted(transitions.items())},
        "mean_page_f1_gain": _interval(records, hosts, before="combined", after="article_body"),
    })
    return report


def main() -> None:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=("dev", "test"), default="dev")
    parser.add_argument("--data", type=Path, default=DEFAULT_FOLDER)
    parser.add_argument("--save", type=Path, help="New aggregate JSON path")
    args = parser.parse_args()
    try:
        if args.save and (args.save.exists() or args.save.is_symlink()):
            raise FileExistsError("Choose a new report file")
        payload = json.dumps(compare(args.data, args.split), indent=2, allow_nan=False)
        if args.save:
            args.save.parent.mkdir(parents=True, exist_ok=True)
            with args.save.open("x", encoding="utf-8", newline="\n") as stream:
                stream.write(payload + "\n")
        print(payload)
    except (ValueError, OSError) as exc:
        parser.exit(1, f"Evaluation failed: {exc}\n")


if __name__ == "__main__":
    main()
