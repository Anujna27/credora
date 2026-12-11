from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class DocumentRecord(Base):
    __tablename__ = "documents"

    document_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    title: Mapped[str] = mapped_column(String(512), nullable=False)
    version: Mapped[str] = mapped_column(String(64), default="1.0", nullable=False)
    source_uri: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    allowed_roles: Mapped[list[str]] = mapped_column(JSON, default=lambda: ["student", "faculty", "admin"], nullable=False)
    allowed_departments: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    allowed_schemes: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    effective_from: Mapped[str | None] = mapped_column(String(32), nullable=True)
    effective_to: Mapped[str | None] = mapped_column(String(32), nullable=True)
    approval_status: Mapped[str] = mapped_column(String(32), default="approved", nullable=False)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    chunks: Mapped[list["ChunkRecord"]] = relationship(back_populates="document", cascade="all, delete-orphan")
    rules: Mapped[list["PolicyRuleRecord"]] = relationship(back_populates="document", cascade="all, delete-orphan")


class ChunkRecord(Base):
    __tablename__ = "chunks"

    chunk_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    document_id: Mapped[str] = mapped_column(ForeignKey("documents.document_id", ondelete="CASCADE"), index=True, nullable=False)
    document_title: Mapped[str] = mapped_column(String(512), nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    page_number: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    section: Mapped[str] = mapped_column(String(256), default="General", nullable=False)
    clause_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    scheme: Mapped[str | None] = mapped_column(String(64), index=True, nullable=True)
    department: Mapped[str | None] = mapped_column(String(128), index=True, nullable=True)
    effective_from: Mapped[str | None] = mapped_column(String(32), nullable=True)
    effective_to: Mapped[str | None] = mapped_column(String(32), nullable=True)
    approval_status: Mapped[str] = mapped_column(String(32), default="approved", index=True, nullable=False)
    allowed_roles: Mapped[list[str]] = mapped_column(JSON, default=lambda: ["student", "faculty", "admin"], nullable=False)
    allowed_departments: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    document: Mapped[DocumentRecord] = relationship(back_populates="chunks")


class PolicyRuleRecord(Base):
    __tablename__ = "policy_rules"

    rule_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    document_id: Mapped[str] = mapped_column(ForeignKey("documents.document_id", ondelete="CASCADE"), index=True, nullable=False)
    document_title: Mapped[str] = mapped_column(String(512), nullable=False)
    rule_type: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    title: Mapped[str] = mapped_column(String(512), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    conditions_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    effect_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    exceptions_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    applicable_schemes: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    applicable_departments: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    effective_from: Mapped[str | None] = mapped_column(String(32), nullable=True)
    effective_to: Mapped[str | None] = mapped_column(String(32), nullable=True)
    page_number: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    section: Mapped[str] = mapped_column(String(256), default="General", nullable=False)
    approval_status: Mapped[str] = mapped_column(String(32), default="approved", index=True, nullable=False)
    allowed_roles: Mapped[list[str]] = mapped_column(JSON, default=lambda: ["student", "faculty", "admin"], nullable=False)
    supersedes_rule_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    document: Mapped[DocumentRecord] = relationship(back_populates="rules")


class CalibrationStateRecord(Base):
    __tablename__ = "calibration_states"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    alpha: Mapped[float] = mapped_column(Float, nullable=False)
    q_hat: Mapped[float] = mapped_column(Float, nullable=False)
    calibration_size: Mapped[int] = mapped_column(Integer, nullable=False)
    empirical_coverage: Mapped[float] = mapped_column(Float, nullable=False)
    scores_json: Mapped[list[float]] = mapped_column(JSON, default=list, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class KnowledgeGapRecord(Base):
    __tablename__ = "knowledge_gaps"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    query_text: Mapped[str] = mapped_column(Text, nullable=False)
    user_role: Mapped[str] = mapped_column(String(32), nullable=False)
    scheme: Mapped[str | None] = mapped_column(String(64), nullable=True)
    department: Mapped[str | None] = mapped_column(String(128), nullable=True)
    reason: Mapped[str] = mapped_column(String(256), nullable=False)
    missing_evidence: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    occurrence_count: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class VerificationAuditRecord(Base):
    __tablename__ = "verification_audits"

    request_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(String(128), nullable=False)
    user_role: Mapped[str] = mapped_column(String(32), nullable=False)
    endpoint: Mapped[str] = mapped_column(String(64), nullable=False)
    query_summary: Mapped[str] = mapped_column(String(512), nullable=False)
    verification_status: Mapped[str] = mapped_column(String(32), nullable=False)
    abstained: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    calibrated_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    z3_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    cited_document_ids: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    cited_rule_ids: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    latency_ms: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
