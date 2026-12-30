"""Deterministic checksums for parsed inputs and completed output files."""

from hashlib import sha256
import json
from pathlib import Path
from typing import BinaryIO


OUTPUTS = ("clean.jsonl", "review.jsonl", "audit.jsonl")


def update_record(digest, row: tuple[str, str, str, str]) -> None:
    """Hash the ID, format, content and source key with unambiguous boundaries."""
    for value in row:
        raw = value.encode("utf-8")
        digest.update(len(raw).to_bytes(8, "little"))
        digest.update(raw)


def file_info(path: Path) -> dict:
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"Expected a regular file for {path.name}")
    with path.open("rb") as stream:
        return stream_info(stream)


def stream_info(stream: BinaryIO) -> dict:
    """Read in fixed-size chunks even if an audit row is very large."""
    digest = sha256()
    size = rows = 0
    while chunk := stream.read(1024 * 1024):
        size += len(chunk)
        rows += chunk.count(b"\n")
        digest.update(chunk)
    return {"bytes": size, "rows": rows, "sha256": digest.hexdigest()}


def stable_summary(summary: dict) -> bytes:
    """Elapsed time varies across replays. Include every other policy and count."""
    stable = {k: v for k, v in summary.items() if k not in {"processing_seconds", "integrity"}}
    return json.dumps(stable, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def manifest(summary: dict, source_sha256: str, files: dict) -> dict:
    if files["clean.jsonl"]["rows"] != summary["written"]:
        raise ValueError("Clean row count disagrees with summary")
    if files["audit.jsonl"]["rows"] != summary["documents"]:
        raise ValueError("Audit row count disagrees with summary")
    body = {"schema": 1, "source_sha256": source_sha256, "files": files}
    checksum = sha256(stable_summary(summary))
    checksum.update(json.dumps(body, sort_keys=True, separators=(",", ":")).encode())
    return {**body, "checksum": checksum.hexdigest()}
