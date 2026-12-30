"""Summarize local review choices without changing a run or exporting any passages."""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Callable, Iterable
import json
from pathlib import Path

from .records import _json_object, _reject_constant
from .review import _MAX_ROWS, _entries, _page_key
from .verify import checked_run

_CHOICES = ("excluded", "reconsider", "later")
_LIMIT = 128 * 1024


def _page(path: Path, summary: dict, size: int) -> tuple[str, list[int], dict[int, str]]:
    """Bind a decision file to the verified run and its ordered selection."""
    if path.is_symlink() or not path.is_file():
        raise ValueError("Expected a regular decision file")
    with path.open("rb") as stream:
        raw = stream.read(_LIMIT + 1)
    if len(raw) > _LIMIT:
        raise ValueError("Decision file exceeds 128 KiB")
    try:
        data = json.loads(raw.decode("utf-8"), object_pairs_hook=_json_object,
                          parse_constant=_reject_constant)
        if (not isinstance(data, dict) or data.keys() - {"schema", "page", "selection", "decisions"}
                or data["schema"] != "klaryon.review.v1" or not isinstance(data["page"], str)):
            raise ValueError
        decisions = data["decisions"]
        if not isinstance(decisions, list) or len(decisions) > _MAX_ROWS:
            raise ValueError
        choices = {}
        for item in decisions:
            if not isinstance(item, dict) or item.keys() != {"row", "choice"}:
                raise ValueError
            row, choice = item["row"], item["choice"]
            if (type(row) is not int or not 1 <= row <= size or row in choices
                    or choice not in _CHOICES):
                raise ValueError
            choices[row] = choice
        if "selection" in data:
            selected = data["selection"]
            if (not isinstance(selected, list) or len(selected) > _MAX_ROWS
                    or not all(type(v) is int and 1 <= v <= size for v in selected)
                    or selected != sorted(set(selected))):
                raise ValueError
        else:
            # Older exports omit the selection. Fully marked pages and the
            # default first page can still be recognized by the same key.
            selected = sorted(choices)
            if data["page"] != _page_key(summary, selected):
                selected = list(range(1, min(100, size) + 1))
    except (KeyError, TypeError, ValueError, RecursionError):
        raise ValueError("Invalid review decisions") from None
    if data["page"] != _page_key(summary, selected) or choices.keys() - set(selected):
        raise ValueError("Wrong run or selection. For older exports, reload the choices on a new page "
                         "with the same selection and save them again")
    return data["page"], selected, choices


def _counts(values: Counter) -> dict:
    return {"rows": values.total(), **{key: values[key] for key in (*_CHOICES, "pending")}}


def summarize_decisions(directory: Path, paths: Iterable[Path] = (), *, examples: int = 0) -> dict:
    """Count each review row once, including those outside the supplied pages."""
    if type(examples) is not int or not 0 <= examples <= 100:
        raise ValueError("Choose 0 to 100 examples per follow-up category")
    directory = Path(directory)
    summary, files = checked_run(directory)
    return _summarize(directory, paths, summary, files, examples=examples)


def _summarize(directory: Path, paths: Iterable[Path], summary: dict, files: dict, *,
               examples: int = 0, observe: Callable[[int, dict], None] | None = None) -> dict:
    """Join choices and review rows, optionally inspecting the same audit stream."""
    size = files["review.jsonl"]["rows"]
    choices = {}
    selected, pages = set(), set()
    repeats = count = 0
    for count, file in enumerate(paths, 1):
        try:
            page, selection, items = _page(Path(file), summary, size)
        except OSError:
            raise ValueError(f"Cannot read decision file {count}") from None
        except ValueError as exc:
            raise ValueError(f"Decision file {count}. {exc}") from None
        selected.update(selection)
        pages.add(page)
        for row, choice in items.items():
            if row in choices:
                if choices[row] != choice:
                    raise ValueError(f"Conflicting decisions at review row {row} in file {count}")
                repeats += 1
            choices[row] = choice

    totals = Counter()
    by_reason, by_state = defaultdict(Counter), defaultdict(Counter)
    samples = {"reconsider": [], "later": []}
    next_pending = None
    for item in _entries(directory, files, show_text=False, observe=observe):
        row = item["row"]
        choice = choices.get(row, "pending")
        if choice == "pending" and next_pending is None:
            next_pending = row
        totals[choice] += 1
        by_state[item["state"]][choice] += 1
        for reason in set(item["reasons"]):
            by_reason[reason][choice] += 1
        if choice in samples and len(samples[choice]) < examples:
            samples[choice].append({key: item[key] for key in (
                "row", "document", "state", "block", "reasons", "start", "end",
            ) if key in item})
    if totals.total() != size:
        raise ValueError("Unexpected review row count")
    result = {
        "files": count, "pages": len(pages), "selected": len(selected),
        "recorded": len(choices), "repeated_decisions": repeats, "next_pending": next_pending,
        "totals": _counts(totals),
        "by_reason": {key: _counts(value) for key, value in sorted(by_reason.items())},
        "by_state": {key: _counts(value) for key, value in sorted(by_state.items())},
    }
    if examples:
        result["examples"] = samples
    return result
