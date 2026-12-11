"""Citation validation against authorized retrieved chunks."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from .schemas import Citation, RetrievedChunk

_NUMERIC_CLAIM_RE = re.compile(
    r"(?:INR|Rs\.?|₹)\s*[\d,]+(?:\.\d+)?|\b\d+(?:\.\d+)?\s*%",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class CitationValidationResult:
    """Result of validating LLM-generated citations against retrieved chunks."""

    valid_citations: list[Citation]
    rejected_count: int
    rejected_chunk_ids: list[str]
    fabricated_quote_count: int = 0


def _normalize_whitespace(text: str) -> str:
    return " ".join(text.split()).lower()


def validate_citations(
    raw_citations: Any,
    chunks_by_id: dict[str, RetrievedChunk],
) -> CitationValidationResult:
    """Validate citations, rejecting nonexistent chunks and preserving Person 1 metadata."""
    if not isinstance(raw_citations, list):
        return CitationValidationResult(valid_citations=[], rejected_count=0, rejected_chunk_ids=[])

    valid: list[Citation] = []
    rejected_ids: list[str] = []
    fabricated_quotes = 0
    seen_pairs: set[tuple[str, str]] = set()

    for item in raw_citations:
        if not isinstance(item, dict):
            continue

        chunk_id = str(item.get("chunk_id", "")).strip()
        if not chunk_id or chunk_id not in chunks_by_id:
            if chunk_id:
                rejected_ids.append(chunk_id)
            continue

        chunk = chunks_by_id[chunk_id]
        raw_quote = str(item.get("quoted_passage", "")).strip()

        # Verify quoted passage actually occurs in the cited chunk; reject fabricated quotes.
        if not raw_quote or _normalize_whitespace(raw_quote) not in _normalize_whitespace(chunk.text):
            fabricated_quotes += 1
            rejected_ids.append(chunk_id)
            continue

        quoted_passage = raw_quote

        dedup_key = (chunk_id, quoted_passage)
        if dedup_key in seen_pairs:
            continue
        seen_pairs.add(dedup_key)

        valid.append(
            Citation(
                document_id=chunk.document_id,
                document_title=chunk.document_title,
                page=chunk.page,
                section=chunk.section,
                chunk_id=chunk.chunk_id,
                quoted_passage=quoted_passage,
                document_version=chunk.document_version,
            )
        )

    return CitationValidationResult(
        valid_citations=valid,
        rejected_count=len(rejected_ids),
        rejected_chunk_ids=rejected_ids,
        fabricated_quote_count=fabricated_quotes,
    )


def detect_unsupported_numeric_claims(
    answer: str,
    valid_citations: list[Citation],
    chunks_by_id: dict[str, RetrievedChunk],
    question: str = "",
) -> list[str]:
    """Detect currency/percentage claims in the answer absent from cited chunks and question."""
    cited_text = _normalize_whitespace(
        " ".join(chunks_by_id[c.chunk_id].text for c in valid_citations if c.chunk_id in chunks_by_id)
    )
    question_text = _normalize_whitespace(question)
    unsupported: list[str] = []
    for match in _NUMERIC_CLAIM_RE.findall(answer):
        normalized_claim = _normalize_whitespace(match)
        if normalized_claim not in cited_text and normalized_claim not in question_text:
            # Also allow matching just the digits (e.g. "40,000" when question had "₹40,000")
            digits = re.sub(r"[^\d.]", "", normalized_claim)
            if digits and digits in re.sub(r"[^\d.]", "", question_text):
                continue
            unsupported.append(match.strip())
    return unsupported
