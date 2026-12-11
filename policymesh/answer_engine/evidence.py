"""Evidence sufficiency assessment and qualitative confidence labeling."""

from __future__ import annotations

from dataclasses import dataclass

from .config import AnswerEngineConfig
from .schemas import (
    ConfidenceLabel,
    ConflictingEvidence,
    EvidenceStatus,
    ResponseState,
    RetrievedChunk,
)


@dataclass(frozen=True)
class EvidenceAssessment:
    """Composite qualitative assessment of retrieved evidence."""

    state: ResponseState
    evidence_status: EvidenceStatus
    confidence_label: ConfidenceLabel
    max_retrieval_score: float


def assess_evidence(
    applicable_chunks: list[RetrievedChunk],
    valid_citation_count: int,
    rejected_citation_count: int,
    missing_information: list[str],
    conflicting_evidence: list[ConflictingEvidence],
    config: AnswerEngineConfig,
) -> EvidenceAssessment:
    """Compute transparent qualitative evidence status and response state.

    Never treats vector similarity as calibrated probability.
    """
    if not applicable_chunks:
        return EvidenceAssessment(
            state=ResponseState.UNSUPPORTED,
            evidence_status=EvidenceStatus.INSUFFICIENT,
            confidence_label=ConfidenceLabel.INSUFFICIENT,
            max_retrieval_score=0.0,
        )

    max_score = max(chunk.retrieval_score for chunk in applicable_chunks)

    if max_score < config.min_retrieval_score:
        return EvidenceAssessment(
            state=ResponseState.UNSUPPORTED,
            evidence_status=EvidenceStatus.INSUFFICIENT,
            confidence_label=ConfidenceLabel.INSUFFICIENT,
            max_retrieval_score=max_score,
        )

    if conflicting_evidence:
        return EvidenceAssessment(
            state=ResponseState.CONFLICT,
            evidence_status=EvidenceStatus.CONFLICTING,
            confidence_label=ConfidenceLabel.LOW,
            max_retrieval_score=max_score,
        )

    if valid_citation_count == 0:
        return EvidenceAssessment(
            state=ResponseState.UNSUPPORTED,
            evidence_status=EvidenceStatus.INSUFFICIENT,
            confidence_label=ConfidenceLabel.INSUFFICIENT,
            max_retrieval_score=max_score,
        )

    if missing_information or rejected_citation_count > 0 or max_score < config.high_relevance_score:
        confidence = (
            ConfidenceLabel.MODERATE
            if max_score >= config.min_retrieval_score and not missing_information
            else ConfidenceLabel.LOW
        )
        return EvidenceAssessment(
            state=ResponseState.UNCERTAIN,
            evidence_status=EvidenceStatus.PARTIAL,
            confidence_label=confidence,
            max_retrieval_score=max_score,
        )

    return EvidenceAssessment(
        state=ResponseState.VERIFIED,
        evidence_status=EvidenceStatus.SUFFICIENT,
        confidence_label=ConfidenceLabel.HIGH,
        max_retrieval_score=max_score,
    )
