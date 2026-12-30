"""Check an offline run in place, optionally replaying it in fresh scratch space."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import closing
from hashlib import sha256
import json
from math import isfinite
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from .integrity import OUTPUTS, file_info, manifest, stable_summary
from .pipeline import run
from .quality import MODES
from .records import _json_object, _reject_constant

_SUMMARY_LIMIT = 1024 * 1024
_ROW_LIMIT = 128 * 1024 * 1024
_FLAGS = ("review_repeats", "review_noise", "wrapped_prose", "article_body", "preserve_math",
          "review_math_images", "review_math_sentences")
_AUDITS = {
    "review_boilerplate": "boilerplate",
    "audit_coherence": "coherence",
    "audit_density": "density",
    "audit_english": "english_audit",
    "audit_corpus": "corpus",
    "audit_information": "information",
    "audit_near": "near_audit",
}


def _read_summary(folder: Path) -> dict:
    path = folder / "summary.json"
    if folder.is_symlink() or not folder.is_dir() or path.is_symlink() or not path.is_file():
        raise ValueError("Expected a run directory with a regular summary.json")
    with path.open("rb") as stream:
        raw = stream.read(_SUMMARY_LIMIT + 1)
    if len(raw) > _SUMMARY_LIMIT:
        raise ValueError("Oversized summary.json")
    try:
        data = json.loads(raw.decode("utf-8"), object_pairs_hook=_json_object,
                          parse_constant=_reject_constant)
        if not isinstance(data, dict):
            raise ValueError
        for key in ("documents", "written", "empty_after_filter", "clean_characters",
                    "source_characters", "masked_occurrences"):
            if type(data[key]) is not int or data[key] < 0:
                raise ValueError
        copies = data["duplicates"]
        if not isinstance(copies, dict) or any(type(n) is not int or n < 0 for n in copies.values()):
            raise ValueError
        total = data["written"] + data["empty_after_filter"] + sum(copies.values())
        if not data["documents"] or total != data["documents"]:
            raise ValueError
        elapsed = data["processing_seconds"]
        if type(elapsed) not in (int, float) or not isfinite(elapsed) or elapsed < 0:
            raise ValueError
        if data["mode"] not in MODES or data["dedup"] not in ("none", "exact", "near"):
            raise ValueError
        if data["mode"] == "baseline" and "preserve_math" in data:
            raise ValueError
        image_flags = {"review_math_images", "review_math_sentences"}.intersection(data)
        if len(image_flags) > 1 or (image_flags and "preserve_math" not in data):
            raise ValueError
        if "review_math_sentences" in data:
            count = data["math_sentences_for_review"]
            total = data["sentences_for_review"]
            if type(count) is not int or type(total) is not int or not 0 <= count <= total:
                raise ValueError
        elif "math_sentences_for_review" in data:
            raise ValueError
        if data["mode"] == "english" and "english_audit" in data:
            raise ValueError
        if any(data[key] is not True for key in _FLAGS if key in data):
            raise ValueError
        if any(not isinstance(data[key], dict) for key in _AUDITS.values() if key in data):
            raise ValueError
        # Reject non-finite floats and excessive nesting in *all* fields,
        # including optional metadata outside the stable summary.
        json.dumps(data, sort_keys=True, allow_nan=False)
    except (KeyError, OverflowError, ValueError, RecursionError):
        raise ValueError("Invalid summary.json") from None
    return data


def _options(summary: dict) -> dict:
    return {
        "mode": summary["mode"], "dedup": summary["dedup"],
        **{flag: flag in summary for flag in _FLAGS},
        **{flag: key in summary for flag, key in _AUDITS.items()},
    }


def _check_manifest(summary: dict, files: dict) -> None:
    stored = summary["integrity"]
    if not isinstance(stored, dict) or type(stored.get("schema")) is not int or stored["schema"] != 1:
        raise ValueError("Unsupported integrity format in summary.json")
    digest = stored.get("source_sha256")
    if not isinstance(digest, str) or not re.fullmatch("[0-9a-f]{64}", digest):
        raise ValueError("Invalid input checksum in summary.json")
    recorded = stored.get("files")
    if not isinstance(recorded, dict):
        raise ValueError("Missing file checksums in summary.json")
    for name in OUTPUTS:
        if recorded.get(name) != files[name]:
            raise ValueError(f"Checksum or size mismatch for {name}")
    expected = manifest(summary, digest, files)
    if json.dumps(stored, sort_keys=True, allow_nan=False) != json.dumps(expected, sort_keys=True):
        raise ValueError("Checksum mismatch for summary.json")


def checked_run(directory: Path, *, allow_legacy: bool = False) -> tuple[dict, dict]:
    """Return the checked summary and file metadata for a local analysis."""
    summary = _read_summary(directory)
    checksums = "integrity" in summary
    if not checksums and not allow_legacy:
        raise ValueError("No stored checksums. Use verify with --source or create a fresh run")
    files = {name: file_info(directory / name) for name in OUTPUTS}
    if checksums:
        _check_manifest(summary, files)
    return summary, files


def checked_rows(path: Path, expected: dict) -> Iterator[tuple[int, dict]]:
    """Stream complete checked files and catch any edit between check and read."""
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"Expected a regular file for {path.name}")
    checksum = sha256()
    count = 0
    with path.open("rb") as stream:
        while line := stream.readline(_ROW_LIMIT + 1):
            if len(line) > _ROW_LIMIT:
                raise ValueError(f"Oversized record in {path.name}")
            count += 1
            checksum.update(line)
            try:
                item = json.loads(line.decode("utf-8"), object_pairs_hook=_json_object,
                                  parse_constant=_reject_constant)
                if not isinstance(item, dict):
                    raise ValueError
            except (ValueError, RecursionError):
                raise ValueError(f"Invalid record in {path.name} at row {count}") from None
            yield count, item
    if checksum.hexdigest() != expected["sha256"] or count != expected["rows"]:
        raise ValueError(f"{path.name} changed during analysis")


def _compression_changes(saved: Path, replay: Path, expected: dict, fresh: dict) -> int:
    """Prove which field changed without accepting a different audit file."""
    original, adjusted = sha256(), sha256()
    count = 0

    def encode(record: dict) -> bytes:
        return (json.dumps(record, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
                + "\n").encode("utf-8")

    try:
        with closing(checked_rows(saved, expected)) as before, closing(checked_rows(replay, fresh)) as after:
            for (_, left), (_, right) in zip(before, after, strict=True):
                raw = encode(left)
                original.update(raw)
                old = left["density"]["compressed_fraction"]
                new = right["density"]["compressed_fraction"]
                if old != new:
                    if not all(type(v) is float and isfinite(v) and v > 0 for v in (old, new)):
                        return 0
                    left["density"]["compressed_fraction"] = new
                    raw = encode(left)
                    count += 1
                adjusted.update(raw)
    except (KeyError, OSError, TypeError, ValueError, OverflowError, RecursionError):
        return 0
    # Reproduce both byte streams exactly. Dictionary equality alone misses
    # changes in key order, number formatting and Boolean versus integer types.
    if original.hexdigest() != expected["sha256"] or adjusted.hexdigest() != fresh["sha256"]:
        return 0
    return count


def verify_run(directory: Path, *, source: Path | None = None) -> dict:
    """Verify stored checksums. Older runs require a replay with explicit input."""
    directory = Path(directory)
    summary, files = checked_run(directory, allow_legacy=source is not None)
    checksums = "integrity" in summary
    if source is not None:
        with TemporaryDirectory(prefix=".klaryon-verify-") as scratch:
            replay = Path(scratch) / "replay"
            result = run(Path(source), replay, **_options(summary))
            fresh = result["integrity"]
            if checksums and summary["integrity"]["source_sha256"] != fresh["source_sha256"]:
                raise ValueError("Parsed input records differ from the saved run")
            same_summary = stable_summary(summary) == stable_summary(result)
            for name in OUTPUTS:
                if fresh["files"][name] != files[name]:
                    if name == "audit.jsonl" and checksums and same_summary and "density" in summary:
                        changed = _compression_changes(directory / name, replay / name,
                                                       files[name], fresh["files"][name])
                        if changed:
                            unit = "row" if changed == 1 else "rows"
                            raise ValueError(
                                f"Replay differs in {name}. Only density.compressed_fraction changed "
                                f"in {changed} {unit}. Clean and review files match. Check the zlib build."
                            )
                    raise ValueError(f"Replay differs in {name}")
            if not same_summary:
                raise ValueError("Replay differs in summary.json")
    return {
        "verified": True, "checksums": checksums, "replayed": source is not None,
        "input_checksum_verified": checksums and source is not None,
        "documents": summary["documents"], "written": summary["written"],
        "empty_after_filter": summary["empty_after_filter"],
        "review_rows": files["review.jsonl"]["rows"],
    }
