"""The Klaryon mark and a fingerprint of the installed source.

Noisy markup enters the prism on the left; clean lines of text leave on the
right. ``klaryon about`` prints the mark with the version and a fingerprint,
a SHA-256 digest over the package's own source files. Two installations with
the same fingerprint run the same rules, so a published fingerprint lets
anyone check that a copy is unmodified.
"""
from __future__ import annotations

import hashlib
from importlib import resources
from pathlib import Path

from . import __version__

MARK = r"""
    <div>%&#@<!--             /\
    #<a>&</a>%<td> ~~~~~~    /  \     ______________________
    <span>&#<p>%&# ~~~~~~~  /    \    ______________________
    <!--%<b>&#</li ~~~~~~  /  <>  \   ______________________
    &#<td>%</a>-->        /________\

                       K  L  A  R  Y  O  N
                  clean text from the noisy web
"""

NOTICE = "Copyright 2026 Klaryon Contributors. Licensed under the Apache License, Version 2.0."


def fingerprint(root: Path | None = None) -> str:
    """SHA-256 over the package source files, independent of line endings and location.

    The default root is read through importlib.resources, so an installed
    package and the portable zip archive give the same value.
    """
    folder = root if root is not None else resources.files(__package__)
    digest = hashlib.sha256()
    files = sorted((p for p in folder.iterdir() if p.is_file() and p.name.endswith((".py", ".html"))),
                   key=lambda p: p.name)
    for path in files:
        data = path.read_bytes().replace(b"\r\n", b"\n")
        digest.update(path.name.encode("utf-8") + b"\0")
        digest.update(len(data).to_bytes(8, "big"))
        digest.update(data)
    return digest.hexdigest()


def about(root: Path | None = None) -> str:
    """The mark, version, notice and source fingerprint as plain ASCII text."""
    value = fingerprint(root)
    lines = [
        MARK.rstrip("\n"),
        "",
        f"    version      {__version__}",
        f"    fingerprint  {value[:16]}  (sha256 {value})",
        f"    {NOTICE}",
    ]
    return "\n".join(lines) + "\n"
