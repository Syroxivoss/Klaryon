# Build the portable command line archive

The portable archive runs on a computer with Python 3.11 or newer, including the standard SQLite module. It contains the Klaryon package, four offline interface templates and the [Apache-2.0 license](../LICENSE). It does not include Python itself. No Rust compiler, package installer, GPU or network connection is required.

## Build once from a trusted checkout

```sh
python -m klaryon --version
python tools/build_zipapp.py --out dist/Klaryon.pyz
python -I dist/Klaryon.pyz --version
```

Use a new destination. The version from the checkout and the archive should agree. The builder reports a byte count and SHA-256 checksum. Keep the checksum alongside your private build notes. Only use an archive you trust. Matching a previously recorded checksum can help detect accidental changes.

The builder includes a fixed list of source files, normalizes line endings to LF and stores entries in a stable order with fixed metadata. Extra documents in the working directory stay out of the archive. Rebuild it after changing runtime files. When adding a runtime module or HTML template, update the list in [the builder](../tools/build_zipapp.py) and run the [archive tests](../tests/test_portable.py). Generated builds are ignored by Git.

## Use it in another folder

Put `Klaryon.pyz` and a saved UTF-8 HTML page called `example.html` in a new folder. Run the following commands there.

```sh
python -I Klaryon.pyz preview example.html --out preview.html
python -I Klaryon.pyz filter example.html --out run
python -I Klaryon.pyz verify run --source example.html
python -I Klaryon.pyz report run --out overview.html
```

Open `preview.html` for the text and decisions. Use `overview.html` to check counts without displaying document text. The preview includes excluded text unless you add `--hide-text`. Inputs and outputs may contain private information even after contact masking. Use new output paths on each run.

The archive accepts the same arguments as `python -m klaryon`. Try `--preserve-math` for [scientific markup](math-notation.md) or `--audit-english` for [warnings in known English prose](english-review.md). Use the same document options on `preview` and `filter`. The full run can include cross-document checks that a preview cannot show.

The archive is a CLI build. For a Python project, use the package from a checkout or an internally built wheel. Keep corpora, review pages and decision files separate from the runtime. There is no public distribution.
