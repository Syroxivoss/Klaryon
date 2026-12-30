"""Locate English warnings in written prose without changing any filter decisions."""

from __future__ import annotations

from collections import Counter

from .quality import Decision, english_spans


class EnglishAudit:
    """Keep spans in both block and clean document coordinates, without excerpts."""

    def __init__(self, mode: str):
        if mode == "english":
            raise ValueError("Choose either --audit-english or --mode english")
        self.documents = self.documents_with_warnings = 0
        self.paragraphs = self.partial = self.paragraphs_with_warnings = 0
        self.sentences = self.characters = 0
        self.rules = Counter()

    def observe(self, decisions: tuple[Decision, ...], rows: list[dict]) -> None:
        self.documents += 1
        position = 0
        before = self.sentences
        for decision, row in zip(decisions, rows, strict=True):
            if decision.action not in {"keep", "partial"}:
                continue
            block = decision.block
            if block.kind != "paragraph":
                position += len(decision.kept_text) + 2
                continue

            self.paragraphs += 1
            self.partial += decision.action == "partial"
            # Sentence review and the audit use the same splitter and protected
            # ranges. Inspect the original block, then intersect with whole runs.
            # No sentence may bridge a gap or include text sent to review.
            warnings = []
            spans = english_spans(block)
            span = next(spans, None)
            for left, right in decision.retained_ranges():
                while span and span.start < right:
                    if left <= span.start and span.end <= right:
                        warnings.append({
                            "start": span.start, "end": span.end, "rules": span.rules,
                            "clean_start": position + span.start - left,
                            "clean_end": position + span.end - left,
                        })
                        self.rules.update(span.rules)
                        self.characters += span.end - span.start
                    span = next(spans, None)
                position += right - left + 2
            if warnings:
                row["english_warnings"] = warnings
                self.paragraphs_with_warnings += 1
                self.sentences += len(warnings)
        self.documents_with_warnings += self.sentences > before

    def summary(self) -> dict:
        return {
            "documents": self.documents, "documents_with_warnings": self.documents_with_warnings,
            "paragraphs": self.paragraphs, "partial_paragraphs": self.partial,
            "paragraphs_with_warnings": self.paragraphs_with_warnings,
            "sentences": self.sentences, "characters": self.characters,
            "by_rule": dict(sorted(self.rules.items())),
        }
