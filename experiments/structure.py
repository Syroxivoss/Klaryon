"""Exact and ordered line checks for the small, authored Markdown contracts."""
from __future__ import annotations

import argparse
from collections import defaultdict
from collections.abc import Iterable
import json
from pathlib import Path
import re
import sys
from typing import Callable


_ROOT = Path(__file__).resolve().parents[1]
FIXTURES = _ROOT / "tests" / "structure"
Pair = tuple[str, str, str, str]


def read_pairs(directory: Path) -> list[Pair]:
    """Read explicitly paired local inputs and expected Markdown in a flat directory."""
    pages = {path.stem: path for path in directory.glob("*.html")}
    expected = {path.stem: path for path in directory.glob("*.md")}
    if not pages or pages.keys() != expected.keys():
        raise ValueError("Supply matching topic.language.html and topic.language.md files with --fixtures")
    pairs = []
    for key, source in sorted(pages.items()):
        if not re.fullmatch(r"[a-z][a-z0-9_-]{0,63}\.[a-z]{2,3}", key):
            raise ValueError("Expected topic.language file names")
        topic, language = key.split(".")
        if "all" in (topic, language) or topic == language:
            raise ValueError("Use distinct feature and language names other than all")
        target = expected[key].read_text(encoding="utf-8").removesuffix("\n")
        pairs.append((topic, language, source.read_text(encoding="utf-8"), target))
    if {feature for feature, *_ in pairs} & {language for _, language, *_ in pairs}:
        raise ValueError("Feature names cannot overlap language codes")
    return pairs


def common_lines(actual: list[str], expected: list[str]) -> int:
    """Length of a longest common subsequence, including spacing and blank lines."""
    counts = [0] * (len(expected) + 1)
    for line in actual:
        previous = 0
        for j, target in enumerate(expected, 1):
            saved = counts[j]
            counts[j] = previous + 1 if line == target else max(counts[j], counts[j - 1])
            previous = saved
    return counts[-1]


def measure(render: Callable[[str], str], cases: Iterable[Pair] | None = None) -> dict:
    """Keep presentation metrics separate from article extraction scores."""
    rows = defaultdict(list)
    if cases is None:
        cases = read_pairs(FIXTURES)
    for feature, language, source, expected in cases:
        actual = render(source)
        a, b = actual.splitlines(), expected.splitlines()
        entry = (int(actual == expected), common_lines(a, b), len(a), len(b))
        for group in ("all", feature, language):
            rows[group].append(entry)
    if not rows:
        raise ValueError("At least one local pair is required")
    result = {}
    for group, cases in rows.items():
        exact, hits, output, reference = map(sum, zip(*cases))
        result[group] = dict(
            pages=len(cases), exact=exact, matched_lines=hits, returned_lines=output,
            expected_lines=reference, precision=hits / output if output else 0,
            recall=hits / reference if reference else 0,
            f1=2 * hits / (output + reference) if output + reference else 0,
        )
    return result


def main() -> int:
    sys.path.insert(0, str(_ROOT))
    from klaryon import extract_markdown, filter_document

    def plain(html: str) -> str:
        return filter_document(html, input_format="html", article_body=True, preserve_math=True).text

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixtures", type=Path, default=FIXTURES, help="Local folder of HTML and Markdown pairs")
    args = parser.parse_args()
    try:
        pairs = read_pairs(args.fixtures)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    result = {"plain": measure(plain, pairs), "markdown": measure(extract_markdown, pairs)}
    print(json.dumps(result, indent=2, sort_keys=True))
    total = result["markdown"]["all"]
    return int(not total["pages"] or total["exact"] != total["pages"])


if __name__ == "__main__":
    raise SystemExit(main())
