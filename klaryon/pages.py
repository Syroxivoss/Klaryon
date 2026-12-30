"""Shared output guards and content security policy for offline HTML pages."""

from base64 import b64encode
from hashlib import sha256
from importlib.resources import files as resources
import json
from pathlib import Path


def resource_hash(template: str, tag: str) -> str:
    content = template.split(f"<{tag}>", 1)[1].split(f"</{tag}>", 1)[0]
    return b64encode(sha256(content.encode("utf-8")).digest()).decode("ascii")


def render_page(template_name: str, payload: dict) -> str:
    template = resources("klaryon").joinpath(template_name).read_text(encoding="utf-8")
    # Bind the executable script and style to their precise, trusted bytes.
    for tag in ("style", "script"):
        template = template.replace("{{" + tag + "-hash}}", resource_hash(template, tag))
    data = json.dumps(payload, separators=(",", ":"), ensure_ascii=True, allow_nan=False)
    data = data.replace("&", "\\u0026").replace("<", "\\u003c").replace(">", "\\u003e")
    return template.replace("{{payload}}", data)


def check_destination(directory: Path | None, destination: Path, page: str) -> None:
    if destination.suffix.lower() not in {".html", ".htm"}:
        raise ValueError("Choose an HTML output file")
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(f"Choose a new {page} page path")
    if directory is not None and destination.resolve().is_relative_to(directory.resolve()):
        raise ValueError("Save the page outside the original run directory")


def write_page(destination: Path, html: str) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(html)
