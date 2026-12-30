"""Fetch or import the pinned Scrapinghub evaluation fixture, without running its code."""

from __future__ import annotations

import argparse
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import re
import tempfile
from urllib.request import urlopen
from zipfile import BadZipFile, ZipFile

COMMIT = "4a3bc979f76c0df73cb95fe272e2fc1b96f9f010"
URL = f"https://codeload.github.com/scrapinghub/article-extraction-benchmark/zip/{COMMIT}"
DIGEST = "dadd9d8bfd20301eee5beca4bf8b0cc277ace91831b85592052f9170f07f2c81"
DEFAULT_FOLDER = Path("work/scrapinghub")
_PREFIX = f"article-extraction-benchmark-{COMMIT}/"
_MAX_ARCHIVE = 64 * 1024**2
_MAX_CONTENT = 16 * 1024**2
_HTML = re.compile(r"html/[0-9a-f]{64}\.html\.gz")
_FIXED = {"LICENSE", "ground-truth.json", "output/trafilatura.json"}


def _read_zip(raw: bytes) -> dict[str, bytes]:
    """Read only the expected files. No archive-provided path is extracted."""
    selected = {}
    remaining = _MAX_CONTENT
    with ZipFile(BytesIO(raw)) as archive:
        for entry in archive.infolist():
            if not entry.filename.startswith(_PREFIX):
                continue
            name = entry.filename.split("/", 1)[1]
            if name not in _FIXED and not _HTML.fullmatch(name):
                continue
            if name in selected or entry.file_size > remaining:
                raise ValueError("Duplicate or oversized archive member")
            with archive.open(entry) as handle:
                data = handle.read(remaining + 1)
            if len(data) > remaining or len(data) != entry.file_size:
                raise ValueError("Unexpected archive member size")
            remaining -= len(data)
            selected[name] = data
    # The digest fixes the exact list, including all 181 page IDs. Hashing
    # members instead of ZIP metadata tolerates GitHub recompressing the ZIP.
    digest = sha256()
    for name, data in sorted(selected.items()):
        digest.update(name.encode() + b"\0" + sha256(data).digest())
    if digest.hexdigest() != DIGEST:
        raise ValueError("Scrapinghub content digest mismatch")
    selected["trafilatura.json"] = selected.pop("output/trafilatura.json")
    return selected


def prepare(folder: Path = DEFAULT_FOLDER, archive: Path | None = None) -> Path:
    """Validate all selected bytes before publishing any file. Never overwrite."""
    if folder.is_symlink():
        raise FileExistsError("Refusing to use a symbolic link as the output folder")
    with (archive.open("rb") if archive else urlopen(URL, timeout=60)) as stream:
        raw = stream.read(_MAX_ARCHIVE + 1)
    if len(raw) > _MAX_ARCHIVE:
        raise ValueError("Archive exceeds the size limit")
    files = _read_zip(raw)
    if folder.exists():
        if folder.is_dir() and not (folder / "html").is_symlink():
            for name, data in files.items():
                dest = folder / name
                if (dest.is_symlink() or not dest.is_file()
                        or dest.stat().st_size != len(data) or dest.read_bytes() != data):
                    break
            else:
                return folder
        raise FileExistsError(f"Existing data differs or is incomplete: {folder}")
    folder.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=folder.parent) as scratch:
        staging = Path(scratch) / "verified"
        staging.mkdir()
        (staging / "html").mkdir()
        for name, data in files.items():
            with (staging / name).open("xb") as handle:
                handle.write(data)
        if folder.exists() or folder.is_symlink():
            raise FileExistsError(folder)
        staging.rename(folder)
    return folder


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, help="Read an existing GitHub ZIP offline")
    parser.add_argument("--output", type=Path, default=DEFAULT_FOLDER)
    args = parser.parse_args()
    try:
        folder = prepare(args.output, args.archive)
    except (OSError, ValueError, BadZipFile) as exc:
        parser.exit(1, f"Preparation failed: {exc}\n")
    print(f"Verified 181 HTML pages, references, Trafilatura results and LICENSE in {folder}")


if __name__ == "__main__":
    main()
