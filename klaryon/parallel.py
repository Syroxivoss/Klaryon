"""Bounded parallel document filtering. Corpus state stays in the reader process."""

from __future__ import annotations

from collections import deque
from collections.abc import Iterable, Iterator

from .quality import Result, filter_document
from .records import _Record

MAX_WORKERS = 32
_BATCH_ROWS = 32
_BATCH_CHARS = 65_536
_LOCAL_CHARS = 1_048_576
_PENDING_CHARS = 8 * 1_048_576
_Parsed = tuple[str, str, int, Result]


def _batches(rows: Iterable[_Record]) -> Iterator[tuple[int, list[_Record]]]:
    batch = []
    size = 0
    for row in rows:
        characters = len(row[2])
        if batch and size + characters > _BATCH_CHARS:
            yield size, batch
            size, batch = 0, []
        batch.append(row)
        size += characters
        if size >= _BATCH_CHARS or len(batch) >= _BATCH_ROWS:
            yield size, batch
            size, batch = 0, []
    if batch:
        yield size, batch


def _parse(inputs: list[tuple[str, str]], options: dict) -> list[Result]:
    return [filter_document(text, input_format=kind, **options) for kind, text in inputs]


def _local(rows: Iterable[_Record], options: dict) -> Iterator[_Parsed]:
    for doc_id, kind, content, group in rows:
        yield doc_id, group, len(content), filter_document(content, input_format=kind, **options)


def _new_pool(workers: int):
    from concurrent.futures import ProcessPoolExecutor
    import multiprocessing

    # Fresh interpreters avoid inheriting open files and SQLite handles.
    return ProcessPoolExecutor(workers, mp_context=multiprocessing.get_context("spawn"))


class DocumentFilter:
    """Consume the input once in order. Reuse one process pool for two-pass reviews."""

    def __init__(self, workers: int, options: dict):
        self.workers = workers
        self.options = options
        self.pool = _new_pool(workers) if workers > 1 else None

    def __enter__(self) -> DocumentFilter:
        return self

    def __exit__(self, *exc) -> None:
        if self.pool is not None:
            self.pool.shutdown(wait=True, cancel_futures=True)

    def process(self, rows: Iterable[_Record]) -> Iterator[_Parsed]:
        if self.pool is None:
            yield from _local(rows, self.options)
            return

        from concurrent.futures.process import BrokenProcessPool

        pending = deque()
        queued = 0

        def drain() -> Iterator[_Parsed]:
            nonlocal queued
            size, metadata, work = pending.popleft()
            queued -= size
            for info, result in zip(metadata, work.result(), strict=True):
                yield (*info, result)

        try:
            for size, batch in _batches(rows):
                # Avoid copying unusually large records across a pipe. Wait
                # for earlier batches so only the next document can be written.
                if size > _LOCAL_CHARS:
                    while pending:
                        yield from drain()
                    yield from _local(batch, self.options)
                    continue
                while pending and (len(pending) >= 2 * self.workers or queued + size > _PENDING_CHARS):
                    yield from drain()
                metadata = [(doc_id, group, len(text)) for doc_id, _, text, group in batch]
                inputs = [(kind, text) for _, kind, text, _ in batch]
                work = self.pool.submit(_parse, inputs, self.options)
                pending.append((size, metadata, work))
                queued += size
            while pending:
                yield from drain()
        except BrokenProcessPool:
            raise ValueError("A document worker stopped unexpectedly. Retry with --workers 1") from None
