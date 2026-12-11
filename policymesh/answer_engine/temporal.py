"""Policy version and temporal awareness utilities."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date

from .schemas import RetrievedChunk

_YEAR_PATTERN = re.compile(r"\b(20\d{2}|19\d{2})\b")


@dataclass(frozen=True)
class TemporalAssessment:
    """Result of evaluating retrieved chunks against a target policy date."""

    target_date: date
    is_historical_query: bool
    applicable_chunks: list[RetrievedChunk]
    superseded_chunks: list[RetrievedChunk]
    future_chunks: list[RetrievedChunk]
    version_notes: list[str]
    has_incompatible_versions: bool


def infer_target_date(question: str, reference_date: date | None = None) -> tuple[date, bool]:
    """Determine the target date for policy evaluation and whether the query is historical."""
    today = reference_date or date.today()
    years = [int(match) for match in _YEAR_PATTERN.findall(question)]
    for year in years:
        if year < today.year:
            return date(year, 12, 31), True
    return today, False


def assess_temporal_applicability(
    chunks: list[RetrievedChunk],
    question: str,
    reference_date: date | None = None,
) -> TemporalAssessment:
    """Classify chunks as applicable, superseded, or future for the target date."""
    target_date, is_historical = infer_target_date(question, reference_date)

    applicable: list[RetrievedChunk] = []
    superseded: list[RetrievedChunk] = []
    future: list[RetrievedChunk] = []
    notes: list[str] = []

    versions_by_doc: dict[str, set[str]] = {}

    for chunk in chunks:
        if chunk.document_version:
            versions_by_doc.setdefault(chunk.document_title, set()).add(chunk.document_version)

        if chunk.effective_from and chunk.effective_from > target_date:
            future.append(chunk)
            continue

        if chunk.valid_to and chunk.valid_to < target_date:
            superseded.append(chunk)
            continue

        applicable.append(chunk)

    has_incompatible_versions = False
    for title, versions in versions_by_doc.items():
        if len(versions) > 1:
            has_incompatible_versions = True
            sorted_versions = ", ".join(sorted(versions))
            notes.append(
                f"Multiple versions ({sorted_versions}) found for '{title}'; "
                f"evaluated against {target_date.isoformat()}."
            )

    if superseded and not applicable:
        notes.append(
            f"Only superseded policy version(s) were retrieved for target date {target_date.isoformat()}."
        )
    elif superseded:
        notes.append(
            f"Excluded {len(superseded)} superseded chunk(s) not valid on {target_date.isoformat()}."
        )

    if future:
        if is_historical and applicable:
            notes.append(
                f"Historical query for {target_date.isoformat()}: newer policy version(s) also exist "
                "and may differ from the historical policy shown."
            )
        else:
            notes.append(
                f"Excluded {len(future)} future-dated chunk(s) not yet effective on {target_date.isoformat()}."
            )

    return TemporalAssessment(
        target_date=target_date,
        is_historical_query=is_historical,
        applicable_chunks=applicable,
        superseded_chunks=superseded,
        future_chunks=future,
        version_notes=notes,
        has_incompatible_versions=has_incompatible_versions,
    )
