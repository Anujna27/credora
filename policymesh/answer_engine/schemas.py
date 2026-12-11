"""Typed Pydantic schemas for Person 2's Answer Generation & Trust Engine."""

from __future__ import annotations

from datetime import date
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field, field_validator


class AnswerMode(str, Enum):
    """Supported response detail/format modes."""

    QUICK = "QUICK"
    DETAILED = "DETAILED"
    COMPARE = "COMPARE"


class ResponseState(str, Enum):
    """Trust and verification state of the generated answer."""

    VERIFIED = "VERIFIED"
    UNCERTAIN = "UNCERTAIN"
    CONFLICT = "CONFLICT"
    UNSUPPORTED = "UNSUPPORTED"
    PROVIDER_ERROR = "PROVIDER_ERROR"


class EvidenceStatus(str, Enum):
    """Assessment of retrieved evidence sufficiency."""

    SUFFICIENT = "SUFFICIENT"
    PARTIAL = "PARTIAL"
    CONFLICTING = "CONFLICTING"
    INSUFFICIENT = "INSUFFICIENT"


class ConfidenceLabel(str, Enum):
    """Transparent qualitative confidence labels (never arbitrary percentages)."""

    HIGH = "HIGH"
    MODERATE = "MODERATE"
    LOW = "LOW"
    INSUFFICIENT = "INSUFFICIENT"


class RetrievedChunk(BaseModel):
    """Chunk contract received from Person 1's retrieval engine."""

    chunk_id: str = Field(..., min_length=1)
    document_id: str = Field(..., min_length=1)
    document_title: str = Field(..., min_length=1)
    text: str = Field(..., min_length=1)
    page: int | None = Field(default=None, ge=1)
    section: str | None = None
    retrieval_score: float = Field(default=0.0, ge=0.0, le=1.0)
    document_version: str | None = None
    effective_from: date | None = None
    valid_to: date | None = None
    is_authorized: bool = True
    metadata: dict[str, Any] = Field(default_factory=dict)


class ConversationTurn(BaseModel):
    """Single turn in a multi-turn conversation."""

    role: str = Field(..., pattern="^(user|assistant)$")
    content: str = Field(..., min_length=1)


class AnswerRequest(BaseModel):
    """Request payload for POST /internal/answer and /api/ask."""

    question: str = Field(..., min_length=1, max_length=4000)
    conversation_id: str | None = None
    answer_mode: AnswerMode = AnswerMode.DETAILED
    customer_context: dict[str, Any] = Field(default_factory=dict)
    retrieved_chunks: list[RetrievedChunk] = Field(default_factory=list)
    conversation_history: list[ConversationTurn] = Field(default_factory=list)
    reference_date: date | None = None

    @field_validator("question")
    @classmethod
    def strip_question(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Question must not be empty.")
        return cleaned


class AskRequest(BaseModel):
    """Public/orchestrated request payload for POST /api/ask (calls Person 1 retrieval)."""

    question: str = Field(..., min_length=1, max_length=4000)
    conversation_id: str | None = None
    answer_mode: AnswerMode = AnswerMode.DETAILED
    customer_context: dict[str, Any] = Field(default_factory=dict)
    conversation_history: list[ConversationTurn] = Field(default_factory=list)
    reference_date: date | None = None
    user_role: str = Field(default="customer", min_length=1)
    top_k: int = Field(default=5, ge=1, le=20)
    filters: dict[str, Any] = Field(default_factory=dict)

    @field_validator("question")
    @classmethod
    def strip_ask_question(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Question must not be empty.")
        return cleaned


class Citation(BaseModel):
    """Validated citation linking an answer claim to a retrieved chunk."""

    document_id: str
    document_title: str
    page: int | None = None
    section: str | None = None
    chunk_id: str
    quoted_passage: str
    document_version: str | None = None


class ConflictingEvidence(BaseModel):
    """Structured representation of contradictory policy passages."""

    topic: str
    claims: list[str] = Field(default_factory=list)
    chunk_ids: list[str] = Field(default_factory=list)


class AnswerResponse(BaseModel):
    """Structured response returned to Person 4 / API callers."""

    answer: str
    state: ResponseState
    evidence_status: EvidenceStatus
    confidence_label: ConfidenceLabel
    citations: list[Citation] = Field(default_factory=list)
    missing_information: list[str] = Field(default_factory=list)
    conflicting_evidence: list[ConflictingEvidence] = Field(default_factory=list)
    uncertainty: str | None = None
    follow_up_questions: list[str] = Field(default_factory=list)
    suggested_actions: list[str] = Field(default_factory=list)
    guardrail_flags: list[str] = Field(default_factory=list)
    policy_version_notes: list[str] = Field(default_factory=list)
    answer_mode: AnswerMode = AnswerMode.DETAILED
