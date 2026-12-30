"""Compare exact private input fields, including records absent from clean text."""
from __future__ import annotations

from hashlib import sha256
from pathlib import Path
import sqlite3

from .integrity import update_record
from .records import sourced_records

PathPair = tuple[Path | str, Path | str]
_GROUP = "source_groups"
_CONTENT = "originals"
_ID = "original_ids"


def _index(db: sqlite3.Connection, source: Path, side: int, summary: dict, fields: list[str]) -> None:
    label = "right" if side else "left"
    if not source.is_file():
        raise ValueError(f"Expected an input file for the {label} run")
    digest = sha256()
    records = 0
    for records, row in enumerate(sourced_records(source), 1):
        doc_id, _, text, group = row
        if _GROUP in fields and not group:
            raise ValueError(f"Missing or invalid source group in {label} input record {records}")
        update_record(digest, row)
        values = {_GROUP: group, _CONTENT: text, _ID: doc_id}
        for kind in fields:
            value = values[kind]
            if kind == _CONTENT and (not value or value.isspace()):
                continue
            key = sha256(value.encode("utf-8")).digest()
            db.execute("""
                INSERT INTO input_keys VALUES (?, ?, ?, ?, 1)
                ON CONFLICT(kind, side, key) DO UPDATE SET n=n+1
            """, (kind, side, key, records))
    if (records != summary["documents"]
            or digest.hexdigest() != summary["integrity"]["source_sha256"]):
        raise ValueError(f"Parsed input records differ from the {label} run")
    db.commit()


def _summarize(db: sqlite3.Connection, field: str, counts: tuple[int, int], examples: int) -> dict:
    shared, left, right = db.execute("""
        SELECT count(*), coalesce(sum(a.n),0), coalesce(sum(b.n),0)
        FROM input_keys a JOIN input_keys b USING (kind, key)
        WHERE a.kind=? AND a.side=0 AND b.side=1
    """, (field,)).fetchone()
    report: dict = {"distinct_shared": shared}
    for side, (name, hits) in enumerate((("left", left), ("right", right))):
        distinct, eligible = db.execute("""
            SELECT count(*), coalesce(sum(n),0) FROM input_keys WHERE kind=? AND side=?
        """, (field, side)).fetchone()
        info = {"records": counts[side]}
        if field == _GROUP:
            info.update(groups=distinct, records_in_shared_groups=hits)
        elif field == _CONTENT:
            info.update(blank_records=counts[side] - eligible, distinct_contents=distinct,
                        records_with_shared_content=hits)
        else:
            info.update(distinct_ids=distinct, records_with_shared_ids=hits)
        report[name] = info
    if examples:
        rows = db.execute("""
            SELECT a.first_record, b.first_record, a.n, b.n
            FROM input_keys a JOIN input_keys b USING (kind, key)
            WHERE a.kind=? AND a.side=0 AND b.side=1
            ORDER BY a.n+b.n DESC, a.first_record, b.first_record LIMIT ?
        """, (field, examples))
        report["examples"] = [
            {"left_record": x, "right_record": y, "left_count": nx, "right_count": ny}
            for x, y, nx, ny in rows
        ]
    return report


def compare_inputs(db: sqlite3.Connection, left: dict, right: dict, examples: int, *,
                   source_groups: PathPair | None, originals: PathPair | None,
                   match_ids: bool) -> dict:
    """Read each requested input pair once, verifying both runs before returning any counts."""
    checks: dict[tuple[str, str], list[str]] = {}
    for paths, field in ((source_groups, _GROUP), (originals, _CONTENT)):
        if paths is None:
            continue
        if (not isinstance(paths, tuple) or len(paths) != 2
                or not all(isinstance(p, (str, Path)) for p in paths)):
            raise ValueError("Choose two original input files for each input check")
        fields = checks.setdefault((str(paths[0]), str(paths[1])), [])
        fields.append(field)
        if field == _CONTENT and match_ids:
            fields.append(_ID)
    if not checks:
        return {}
    db.execute("""
        CREATE TABLE input_keys (
            kind TEXT, side INTEGER, key BLOB, first_record INTEGER, n INTEGER,
            PRIMARY KEY(kind, side, key)
        ) WITHOUT ROWID
    """)
    result = {}
    for paths, fields in checks.items():
        _index(db, Path(paths[0]), 0, left, fields)
        _index(db, Path(paths[1]), 1, right, fields)
        for field in fields:
            result[field] = _summarize(db, field, (left["documents"], right["documents"]), examples)
    return result
