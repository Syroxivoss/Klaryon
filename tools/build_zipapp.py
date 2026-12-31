"""Build a deterministic, standard-library-only Klaryon command line archive."""

from argparse import ArgumentParser
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile, ZipInfo


# Explicit inputs keep local datasets, experiments, caches and extra files out.
_MODULES = """
__init__ __main__ appeals article benchmark boilerplate boundaries budget charset cli coherence consent contacts corpus
data_grid decisions dedup density directories disclosure editorial embedded endmatter english english_audit enumeration field_lists html indexed
information input_overlap integrity interrupted jats jats_xml journal linked_fields mailings
markdown markdown_inline markdown_layout markdown_table math_markdown
noise notation opening overlap pages parallel photos pipeline preview publisher quality recommendations records references repetition
report review samples sections sentences signature stories streaming subtitles technical types units verify visibility widgets
""".split()
_RESOURCES = ("preview.html", "report.html", "review.html", "sample.html")
_ENTRY = b"""from klaryon.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
"""


def _archive(package: Path) -> bytes:
    if package.is_symlink() or not package.is_dir():
        raise ValueError("Expected a local klaryon package directory")
    contents = {"__main__.py": _ENTRY}
    for name in ("LICENSE", "NOTICE"):
        legal = Path(__file__).resolve().parents[1] / name
        if legal.is_symlink() or not legal.is_file():
            raise ValueError(f"Expected the local project {name}")
        contents[name] = legal.read_text(encoding="utf-8").encode("utf-8")
    for name in [*(mod + ".py" for mod in _MODULES), *_RESOURCES]:
        source = package / name
        if source.is_symlink() or not source.is_file():
            raise ValueError(f"Missing or linked runtime file: {name}")
        contents["klaryon/" + name] = source.read_text(encoding="utf-8").encode("utf-8")
    buffer = BytesIO()
    # Stored entries avoid compressor differences. Source text uses LF and
    # ZipInfo defaults to the earliest DOS timestamp regardless of file times.
    with ZipFile(buffer, "w") as archive:
        for name, data in sorted(contents.items()):
            item = ZipInfo(name)
            item.create_system = 3
            item.external_attr = 0o100644 << 16
            archive.writestr(item, data)
    return buffer.getvalue()


def build(destination: Path) -> dict:
    """Write one new archive from the adjacent source checkout."""
    destination = Path(destination)
    if destination.suffix.lower() != ".pyz":
        raise ValueError("Choose a .pyz output file")
    package = Path(__file__).resolve().parents[1] / "klaryon"
    data = _archive(package)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("xb") as output:
        output.write(data)
    return {"bytes": len(data), "sha256": sha256(data).hexdigest()}


def main() -> int:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True, help="New .pyz archive")
    args = parser.parse_args()
    try:
        stats = build(args.out)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    print(f'{stats["bytes"]} bytes  SHA-256 {stats["sha256"]}')
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
