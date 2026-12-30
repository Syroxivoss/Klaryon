# Verify a completed run

Run these commands on a local file. The first command needs a new directory. Both checks leave the original run and the input untouched.

```sh
python -m klaryon filter article.html --out runs/article --article-body
python -m klaryon verify runs/article
python -m klaryon verify runs/article --source article.html
```

The short check reads the three JSONL files in chunks. It compares their bytes, row counts and SHA-256 checksums against the information stored in `summary.json`. It also checks the saved settings and totals. The duration can vary across runs and is excluded from the checksum. File names and JSONL bytes must match, including line endings. The checks work with empty clean and review files.

The second check also filters the supplied input again using the settings in the saved summary. It needs enough temporary disk space for another run. The saved and replayed JSONL outputs must match exactly. The verifier compares the parsed input before masking and filtering, so it can detect changes in discarded paragraphs and differences hidden by contact masking.

## Read the result

| Field | Meaning when true |
| --- | --- |
| `verified` | All requested checks succeeded. The process exits with status 0. |
| `checksums` | Saved checksums were available and matched. |
| `replayed` | A fresh run matched all three JSONL files and the stable summary fields. |
| `input_checksum_verified` | The parsed input also matched the saved input checksum. |

`documents`, `written` and `empty_after_filter` count documents. `review_rows` counts review entries, which can include several sentences from the same paragraph.

For an older run without checksums, supply `--source`. A matching replay confirms that the current filter produces the same outputs and summary. The input checksum remains unverified. A different filter version can produce different decisions. Preserve the original directory and rerun the original version when investigating a mismatch.

For a byte-for-byte replay use the same Klaryon, Python and library versions. In particular, `--audit-density` records a compression ratio. Different zlib builds can produce different ratios for identical text. The checksum-only check works across builds.

If the input checksum, stable summary, clean text and review file all match, the verifier can investigate an audit mismatch. It counts rows where only the numeric `density.compressed_fraction` changed. The diagnostic requires an exact reconstruction of both audit files with those substitutions. A second change, even a different key order or line ending, suppresses this hint.

A different ratio still fails strict replay. Compare the compression library on each machine with the following command. This check identifies which field changed. It cannot establish why it changed.

```sh
python -c "import zlib, sys; print(sys.version.split()[0], zlib.ZLIB_RUNTIME_VERSION, getattr(zlib, 'ZLIBNG_VERSION', ''))"
```

## Input identity and limits

The input checksum covers the ordered ID, format, original decoded content and source group of each parsed record. Ignored metadata, compression and equivalent JSON formatting do not affect it. A change to a source group does, even if source review was disabled. The checksum is for the whole sequence. No source path or per-document input hash is stored in the summary.

Keep every run private, including its checksums. This check detects accidental changes, incomplete copies and inconsistent replays. Anyone able to replace both the files and their checksums can recreate a consistent directory. Verification cannot establish authorship, data rights, factual quality or anonymity.

If verification fails, the command exits with a nonzero status. Preserve the files and compare a fresh run in another directory. Never repair a mismatch by editing the saved checksum.

## Python

```python
from pathlib import Path
from klaryon.verify import verify_run

result = verify_run(Path("runs/article"), source=Path("article.html"))
print(result["written"], result["review_rows"])
```
