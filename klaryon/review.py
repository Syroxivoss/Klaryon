"""Build a standalone, read-only review page from a verified local run."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import re

from .pages import check_destination, render_page, write_page
from .types import CONTINUATION_LABELS, HEADING_MARKERS, NUMBERED_HEADING, SHARE_LABELS, TAB_NOTICE
from .verify import checked_rows, checked_run

_LABEL = re.compile(r"[a-z][a-z0-9_]{0,63}")
_MAX_ROWS = 500
_MAX_CHARS = 2400


def _label(value: object) -> bool:
    return isinstance(value, str) and _LABEL.fullmatch(value) is not None


def _quote_controls(block: dict) -> None:
    """Accept only an initial link label, a trailing tab notice or one of each."""
    spans = block.get("review_spans", [])
    if (block["kind"] != "paragraph" or block["region"] != "article" or block["action"] != "partial"
            or block["reason"] != ["quote_control"] or "quoted_speaker" not in block["signals"]
            or block["masks"] or block.get("math_images") or not 1 <= len(spans) <= 2
            or any(s["rules"] != block["reason"] or "source_start" in s or "source_end" in s for s in spans)
            or (len(spans) == 2 and (spans[0]["start"] != 0 or spans[0]["end"] + 11 > spans[1]["start"]))):
        raise ValueError



def _entry(item: dict, block: dict, span: dict | None, *, show_text: bool) -> dict:
    """Validate row correspondence before retaining any display fields."""
    text = item["text"]
    reasons = item["reason"]
    if not isinstance(text, str) or not isinstance(reasons, list) or not 1 <= len(reasons) <= 64:
        raise ValueError
    if not all(_label(label) for label in (*reasons, block["kind"], block["region"])):
        raise ValueError
    if type(item["index"]) is not int or item["index"] != block["index"]:
        raise ValueError
    fields = {
        "block": item["index"], "kind": block["kind"], "region": block["region"],
        "reasons": reasons, "characters": len(text),
    }
    if "cues" in block:
        cues = block["cues"]
        if (block["region"] != "subtitle" or not isinstance(cues, list) or len(cues) != 2
                or not all(type(c) is int for c in cues) or not 1 <= cues[0] <= cues[1] <= 2**53 - 1):
            raise ValueError
        fields["cues"] = cues
        if block["kind"] == "preview":
            target = block["covered_by_cue"]
            if type(target) is not int or not cues[1] < target <= 2**53 - 1:
                raise ValueError
            fields["covered_by_cue"] = target
    positions = ("start", "end", "source_start", "source_end")
    if reasons == ["quote_control"]:
        _quote_controls(block)
        if span is None or span not in block["review_spans"]:
            raise ValueError
        if span["start"] == 0:
            if not 1 <= len(text) <= 62 or not text[0].isupper() or not text.replace(" ", "").isalpha():
                raise ValueError
        elif span["start"] < 11 or not TAB_NOTICE.fullmatch(text):
            raise ValueError
    if span is None:
        if reasons != block["reason"] or any(name in item for name in positions):
            raise ValueError
    else:
        if reasons != span["rules"]:
            raise ValueError
        if reasons == ["heading_marker"] and (
            block["kind"] != "heading" or block["action"] not in {"partial", "drop"}
            or "source_start" in span
            or (text not in HEADING_MARKERS and "numbered_heading_link" not in block["signals"])
            or ("numbered_heading_link" in block["signals"] and (
                not NUMBERED_HEADING.fullmatch(text) or span["start"] < 12
                or block["region"] not in {"article", "main"} or block["masks"]
                or block["reason"] not in (["heading_marker"], ["heading_marker", "block_copy"])
                or len(block["review_spans"]) != 1 or block.get("math_images")
            ))
        ):
            raise ValueError
        if reasons == ["share_prompt"] and (
            block["kind"] != "paragraph" or block["action"] != "partial" or block["reason"] != reasons
            or text.casefold() not in SHARE_LABELS or "source_start" in span or span["start"] < 48
            or len(block["review_spans"]) != 1 or block["masks"] or "share_quote" not in block["signals"]
        ):
            raise ValueError
        if reasons == ["continuation_prompt"] and (
            block["kind"] != "paragraph" or block["action"] != "partial" or block["reason"] != reasons
            or text.replace("İ", "i").casefold() not in CONTINUATION_LABELS
            or "source_start" in span or span["start"] < 49 or block["region"] not in {"article", "main"}
            or len(block["review_spans"]) != 1 or block["masks"] or block.get("math_images")
            or "local_continuation" not in block["signals"]
        ):
            raise ValueError
        if reasons == ["math_image_sentence"] and (
            block["kind"] != "paragraph" or block["action"] != "partial" or not block.get("math_images")
            or block["reason"] != reasons or "source_start" in span
        ):
            raise ValueError
        for name in positions:
            if name not in span and name not in item:
                continue
            if type(item[name]) is not int or item[name] < 0 or item[name] != span[name]:
                raise ValueError
            fields[name] = item[name]
        if fields["end"] - fields["start"] != len(text):
            raise ValueError
        if "source_start" in fields or "source_end" in fields:
            if not fields["source_start"] < fields["source_end"] <= fields["start"]:
                raise ValueError
    if show_text:
        fields["text"] = text[:_MAX_CHARS]
    return fields


def _entries(directory: Path, files: dict, *, show_text: bool,
             observe: Callable[[int, dict], None] | None = None) -> Iterator[dict]:
    """Join two ordered streams without retaining or exporting document IDs."""
    review = checked_rows(directory / "review.jsonl", files["review.jsonl"])
    audit = checked_rows(directory / "audit.jsonl", files["audit.jsonl"])
    with closing(review), closing(audit):
        for number, record in audit:
            try:
                if not isinstance(record["id"], str) or not isinstance(record["blocks"], list):
                    raise ValueError
                state = "written" if record["written"] else "duplicate" if record["duplicate"] else "empty"
                for index, block in enumerate(record["blocks"]):
                    spans = block.get("review_spans", [])
                    if not isinstance(spans, list) or block["index"] != index:
                        raise ValueError
                    if not spans and block["action"] == "review":
                        spans = [None]
                    for span in spans:
                        pair = next(review, None)
                        if pair is None:
                            raise ValueError
                        row, item = pair
                        if item["id"] != record["id"]:
                            raise ValueError
                        fields = _entry(item, block, span, show_text=show_text)
                        yield {"row": row, "document": number, "state": state, **fields}
            except (KeyError, ValueError, TypeError, AttributeError):
                raise ValueError(f"Inconsistent review data at input record {number}") from None
            if observe is not None:
                observe(number, record)
        if next(review, None) is not None:
            raise ValueError("Review entries without matching audit records")


def _page_key(summary: dict, selection: list[int]) -> str:
    scope = [summary["integrity"]["checksum"], selection]
    return sha256(json.dumps(scope, separators=(",", ":")).encode()).hexdigest()


def build_review(directory: Path, destination: Path, *, limit: int = 100,
                 start: int = 1, reason: str | None = None, hide_text: bool = False) -> dict:
    """Write one new private file. Finish checking the entire run before writing."""
    directory, destination = Path(directory), Path(destination)
    if type(limit) is not int or not 1 <= limit <= _MAX_ROWS:
        raise ValueError(f"Choose a limit between 1 and {_MAX_ROWS}")
    if type(start) is not int or start < 1 or start > 2**53 - 1:
        raise ValueError("Choose a positive review row number")
    if reason is not None and not _label(reason):
        raise ValueError("Expected a lowercase review rule name")
    check_destination(directory, destination, "review")

    summary, files = checked_run(directory)
    entries = []
    matched = clipped = 0
    next_start = None
    for item in _entries(directory, files, show_text=not hide_text):
        if reason is not None and reason not in item["reasons"]:
            continue
        matched += 1
        if item["row"] < start:
            continue
        if len(entries) < limit:
            entries.append(item)
            clipped += not hide_text and item["characters"] > _MAX_CHARS
        elif next_start is None:
            next_start = item["row"]

    totals = {
        "review_rows": files["review.jsonl"]["rows"], "matching_rows": matched,
        "shown": len(entries), "start": start, "next_start": next_start,
        "reason": reason, "hide_text": hide_text, "clipped": clipped,
    }
    page_key = _page_key(summary, [item["row"] for item in entries])
    html = render_page("review.html", {"page": page_key, "totals": totals, "rows": entries})
    write_page(destination, html)
    return totals
