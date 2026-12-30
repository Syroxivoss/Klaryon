# Optional Rust experiments for word sequences

The installed filter uses Python. These two experiments use a dependency-free Rust crate and a release library built in a trusted checkout. The library receives only word IDs. Zero marks a sentence boundary.

## Reproduce from the repository root

```sh
cargo test --locked --offline --manifest-path native/phrase_windows/Cargo.toml
cargo build --locked --offline --release --manifest-path native/phrase_windows/Cargo.toml
python -B -m experiments.native_windows
python -B -m experiments.native_density
```

Use an installed Rust toolchain and a working platform linker. Build into Cargo's default target directory. Both commands look for the library under `native/phrase_windows/target/release` and fail if the file is missing or a result disagrees. Neither command downloads a dataset.

## Five-word windows

The [library](../native/phrase_windows/src/lib.rs) counts overlapping sequences of five unsigned 64-bit IDs inside each sentence. The [harness](../experiments/native_windows.py) first checks 104 deterministic cases against a Python reference, including long runs, full-width IDs and zero boundaries.

The timing comparison rotates Python counting, native counting over prepacked IDs and native counting including conversion. Look at the conversion-inclusive median when deciding whether further integration is worthwhile. These are synthetic measurements. They exclude parsing, ID assignment, document frequencies, persistent phrase ownership, SQLite and disk time.

## Document density

The [second counter](../native/phrase_windows/src/density.rs) uses unsigned 32-bit IDs assigned within each document. Trigrams stop at sentence boundaries. The 50-word vocabulary window continues across sentences. The Python scanner owns Unicode handling, the prose limit, compression and ratio calculations. The [density harness](../experiments/native_density.py) compares the integer totals and final measurements on 136 synthetic cases.

For an optional end-to-end check with the existing local article fixture, run the following from a dedicated process.

```sh
python -B -m experiments.native_density --data work/scrapinghub --repeats 6
```

The harness alternates execution order and reports median seconds for the document audit alone, a text run and an HTML run with article selection. Both runs include file handling and filtering with the density audit enabled. Only the measurement function is temporarily replaced inside the process. The comparison checks all measurements, stable summaries and output checksums. Temporary runs are discarded after each trial. Packing and function calls can outweigh the savings for short documents.

## Integration criteria

The experiment counts windows inside a document. The existing corpus audit also tracks which documents share terms and phrases. A local count cannot replace that cross-document index. Before changing the default, verify parity on real inputs, benchmark end-to-end throughput and memory, and keep a tested Python fallback. The Python package does not load a native library during normal filtering.
