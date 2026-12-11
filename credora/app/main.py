from __future__ import annotations

import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated

import httpx
from fastapi import Depends, FastAPI, HTTPException, Query, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from sqlalchemy import desc, or_
from sqlalchemy.orm import Session

from app.auth.rbac import (
    create_access_token,
    get_current_user,
    require_internal_service_token,
    require_roles,
)
from app.config import Settings, get_settings
from app.database import init_db, get_db
from app.llm import generate_answer
from app.models import (
    ChunkRecord,
    DocumentRecord,
    KnowledgeGapRecord,
    PolicyRuleRecord,
    VerificationAuditRecord,
    CalibrationStateRecord,
)
from app.reasoning.conformal import ConformalCalibrator
from app.reasoning.z3_verifier import Z3PolicyVerifier
from app.retrieval.embeddings import EmbeddingProvider
from app.retrieval.hybrid import HybridRetriever
from app.retrieval.qdrant_store import QdrantVectorStore
from app.schemas import (
    AskRequest,
    AskResponse,
    CalibrationFitRequest,
    CalibrationStatusResponse,
    ChunksBatchIngestRequest,
    DocumentIngestRequest,
    GraphResolveRequest,
    GraphResolveResponse,
    HealthResponse,
    IngestResponse,
    KnowledgeGapResponse,
    RulesBatchIngestRequest,
    SimulateRequest,
    SimulateResponse,
    UncertaintyInfo,
    UserContext,
    VerifyRequest,
    VerifyResponse,
)
from app.schemas import (
    ActionSuggestionRequest,
    ActionSuggestionResponse,
    DraftRequest,
    DraftResponse,
    LoanChecklistRequest,
    LoanChecklistResponse,
    LoanEligibilityRequest,
    LoanEligibilityResponse,
    LoanSimulationRequest,
    LoanSimulationResponse,
)
from app.policymesh import (
    evaluate_loan,
    generate_checklist,
    generate_draft,
    simulate_loan,
    suggest_actions,
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


settings = get_settings()
app = FastAPI(
    title=settings.app_name,
    version="1.0.0",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

init_db()

embedder = EmbeddingProvider(settings)
qdrant_store = QdrantVectorStore(settings)
hybrid_retriever = HybridRetriever(embedder, qdrant_store)
verifier = Z3PolicyVerifier()
calibrator = ConformalCalibrator(settings.conformal_alpha)


def _merge_document_metadata(db: Session, doc: DocumentIngestRequest) -> DocumentRecord:
    record = db.get(DocumentRecord, doc.document_id)
    if record is None:
        record = DocumentRecord(document_id=doc.document_id)
    record.title = doc.title
    record.version = doc.version
    record.source_uri = doc.source_uri
    record.allowed_roles = doc.allowed_roles
    record.allowed_departments = doc.allowed_departments
    record.allowed_schemes = doc.allowed_schemes
    record.effective_from = doc.effective_from
    record.effective_to = doc.effective_to
    record.approval_status = doc.approval_status
    record.metadata_json = doc.metadata
    db.add(record)
    return record


def _chunk_record(chunk) -> ChunkRecord:
    return ChunkRecord(
        chunk_id=chunk.chunk_id,
        document_id=chunk.document_id,
        document_title=chunk.document_title,
        text=chunk.text,
        page_number=chunk.page_number,
        section=chunk.section,
        clause_id=chunk.clause_id,
        scheme=chunk.scheme,
        department=chunk.department,
        effective_from=chunk.effective_from,
        effective_to=chunk.effective_to,
        approval_status=chunk.approval_status,
        allowed_roles=chunk.allowed_roles,
        allowed_departments=chunk.allowed_departments,
        metadata_json=chunk.metadata,
    )


def _rule_record(rule) -> PolicyRuleRecord:
    return PolicyRuleRecord(
        rule_id=rule.rule_id,
        document_id=rule.document_id,
        document_title=rule.document_title,
        rule_type=rule.rule_type,
        title=rule.title,
        description=rule.description,
        conditions_json=[c.model_dump() for c in rule.conditions],
        effect_json=rule.effect.model_dump(),
        exceptions_json=[c.model_dump() for c in rule.exceptions],
        applicable_schemes=rule.applicable_schemes,
        applicable_departments=rule.applicable_departments,
        effective_from=rule.effective_from,
        effective_to=rule.effective_to,
        page_number=rule.page_number,
        section=rule.section,
        approval_status=rule.approval_status,
        allowed_roles=rule.allowed_roles,
        supersedes_rule_id=rule.supersedes_rule_id,
    )


def _integration_status(cfg: Settings) -> dict[str, str]:
    def check(url: str, key: str) -> str:
        if not url:
            return "not_configured"
        headers = {key: cfg.person1_api_key} if url == cfg.person1_api_url and cfg.person1_api_key else {}
        if url == cfg.person2_api_url and cfg.person2_api_key:
            headers = {"X-API-Key": cfg.person2_api_key}
        try:
            with httpx.Client(timeout=min(cfg.integration_timeout_seconds, 2.0)) as client:
                response = client.get(f"{url}/health", headers=headers)
            return "available" if response.status_code < 400 else f"http_{response.status_code}"
        except httpx.HTTPError:
            return "unavailable"

    return {
        "person1": check(cfg.person1_api_url, "X-API-Key"),
        "person2": check(cfg.person2_api_url, "X-API-Key"),
    }


@app.get("/health", response_model=HealthResponse)
def health(db: Session = Depends(get_db), cfg: Settings = Depends(get_settings)) -> HealthResponse:
    integrations = _integration_status(cfg)
    return HealthResponse(
        status="ok",
        service=cfg.app_name,
        version="1.0.0",
        qdrant_mode=qdrant_store.mode,
        qdrant_points=qdrant_store.count_points(),
        z3_available=True,
        llm_provider=cfg.llm_provider,
        embedding_provider=cfg.embedding_provider,
        auth_mode=cfg.auth_mode,
        integrations=integrations,
    )


@app.post("/api/auth/token")
def issue_dev_token(
    user_id: str = Query(min_length=1, max_length=128),
    role: str = Query(pattern="^(student|faculty|admin)$"),
    department: str | None = None,
    scheme: str | None = None,
    cfg: Settings = Depends(get_settings),
):
    if cfg.app_env == "production":
        raise HTTPException(status_code=403, detail="Dev token issuance is disabled in production.")
    token = create_access_token(
        user_id=user_id,
        role=role,  # type: ignore[arg-type]
        department=department,
        scheme=scheme,
        settings=cfg,
    )
    return {"access_token": token, "token_type": "bearer"}


@app.post("/api/ingest/document", response_model=IngestResponse)
def ingest_document(
    request: DocumentIngestRequest,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_roles("faculty", "admin")),
) -> IngestResponse:
    _merge_document_metadata(db, request)
    chunks = []
    rules = []
    for chunk in request.chunks:
        if chunk.document_id != request.document_id:
            raise HTTPException(422, "Chunk document_id must match document document_id.")
        db.merge(_chunk_record(chunk))
        chunks.append(chunk)
    for rule in request.rules:
        if rule.document_id != request.document_id:
            raise HTTPException(422, "Rule document_id must match document document_id.")
        db.merge(_rule_record(rule))
        rules.append(rule)
    db.commit()

    if chunks:
        qdrant_store.upsert_chunks(chunks, embedder.embed_texts([c.text for c in chunks]))
    return IngestResponse(
        status="ok",
        documents_upserted=1,
        chunks_indexed=len(chunks),
        rules_upserted=len(rules),
        qdrant_collection=qdrant_store.collection_name,
    )


@app.post("/api/ingest/chunks", response_model=IngestResponse)
def ingest_chunks(
    request: ChunksBatchIngestRequest,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_roles("faculty", "admin")),
) -> IngestResponse:
    for chunk in request.chunks:
        if db.get(DocumentRecord, chunk.document_id) is None:
            raise HTTPException(404, f"Document {chunk.document_id} is not ingested.")
        db.merge(_chunk_record(chunk))
    db.commit()
    vectors = embedder.embed_texts([c.text for c in request.chunks])
    qdrant_store.upsert_chunks(request.chunks, vectors)
    return IngestResponse(status="ok", chunks_indexed=len(request.chunks), qdrant_collection=qdrant_store.collection_name)


@app.post("/api/ingest/rules", response_model=IngestResponse)
def ingest_rules(
    request: RulesBatchIngestRequest,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_roles("faculty", "admin")),
) -> IngestResponse:
    for rule in request.rules:
        if db.get(DocumentRecord, rule.document_id) is None:
            raise HTTPException(404, f"Document {rule.document_id} is not ingested.")
        db.merge(_rule_record(rule))
    db.commit()
    return IngestResponse(status="ok", rules_upserted=len(request.rules), qdrant_collection=qdrant_store.collection_name)


@app.post("/api/ask", response_model=AskResponse)
def ask(
    request: AskRequest,
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user),
    cfg: Settings = Depends(get_settings),
) -> AskResponse:
    started = time.perf_counter()
    ctx = request.context
    scheme = ctx.scheme or user.scheme
    department = ctx.department or user.department
    retrieved = hybrid_retriever.retrieve(
        db=db,
        query=request.query,
        user=user,
        top_k=request.top_k,
        scheme=scheme,
        department=department,
        reference_date=ctx.reference_date,
        include_pending=ctx.include_pending_for_admin,
    )
    citations = [chunk.to_citation() for chunk in retrieved]
    evidence_score = max((c.retrieval_score for c in citations), default=0.0)

    records = db.query(PolicyRuleRecord).all()
    rules = [verifier.record_to_schema(r) for r in records]
    verification = verifier.verify(
        rules=rules,
        user=user,
        facts=ctx.facts,
        scheme=scheme,
        department=department,
        reference_date=ctx.reference_date,
        include_pending=ctx.include_pending_for_admin,
    )

    evidence_ok = evidence_score >= cfg.min_retrieval_score and len(citations) > 0
    status_value = verification.verification_status
    if not evidence_ok:
        status_value = "UNSUPPORTED"
    elif status_value in {"CONFLICT", "UNSUPPORTED"}:
        status_value = status_value

    abstained = (
        not evidence_ok
        or status_value in {"CONFLICT", "UNSUPPORTED"}
        or (status_value == "UNCERTAIN" and len(ctx.facts) == 0)
    )
    reason = None
    missing_evidence: list[str] = []
    missing_facts = verification.missing_facts
    if not evidence_ok:
        reason = "Insufficient authorized evidence met the retrieval threshold."
        missing_evidence.append("No sufficiently relevant authorized document chunk was found.")
    elif status_value == "CONFLICT":
        reason = "Applicable institutional rules conflict."
    elif status_value == "UNSUPPORTED":
        reason = "No applicable authorized rule or evidence supports an answer."

    calibration = db.query(CalibrationStateRecord).order_by(desc(CalibrationStateRecord.created_at)).first()
    nonconformity = 1.0 - evidence_score if evidence_ok else 1.0
    prediction_set, is_calibrated = calibrator.predict(
        nonconformity,
        calibration.q_hat if calibration else None,
        calibration.calibration_size if calibration else 0,
    )
    confidence = None
    if is_calibrated and calibration:
        confidence = round(max(0.0, 1.0 - nonconformity), 4)
    uncertainty = UncertaintyInfo(
        is_calibrated=is_calibrated,
        calibrated_confidence=confidence,
        nonconformity_score=round(nonconformity, 6),
        conformal_threshold_q_hat=calibration.q_hat if calibration else None,
        target_coverage=round(1.0 - cfg.conformal_alpha, 4),
        prediction_set=prediction_set,
        calibration_size=calibration.calibration_size if calibration else 0,
        explanation="Conformal confidence is based on retrieval nonconformity and calibration samples.",
    )

    follow_up = missing_facts[:5]
    answer = generate_answer(request.query, citations, verification.rule_traces, cfg, abstained)
    request_id = str(uuid.uuid4())

    if reason:
        gap_reason = "unsupported_evidence" if not evidence_ok else status_value.lower()
        existing = db.query(KnowledgeGapRecord).filter(
            KnowledgeGapRecord.query_text == request.query,
            KnowledgeGapRecord.user_role == user.role,
        ).first()
        if existing:
            existing.occurrence_count += 1
        else:
            db.add(KnowledgeGapRecord(
                query_text=request.query,
                user_role=user.role,
                scheme=scheme,
                department=department,
                reason=gap_reason,
                missing_evidence=missing_evidence or missing_facts,
            ))
    db.add(VerificationAuditRecord(
        request_id=request_id,
        user_id=user.user_id,
        user_role=user.role,
        endpoint="/api/ask",
        query_summary=request.query[:512],
        verification_status=status_value,
        abstained=abstained,
        calibrated_confidence=confidence,
        z3_status=verification.z3_status,
        cited_document_ids=list(dict.fromkeys(c.document_id for c in citations)),
        cited_rule_ids=[t.rule_id for t in verification.rule_traces],
        latency_ms=round((time.perf_counter() - started) * 1000.0, 3),
    ))
    db.commit()

    return AskResponse(
        request_id=request_id,
        query=request.query,
        answer=answer,
        verification_status=status_value,
        abstained=abstained,
        abstention_reason=reason,
        citations=citations,
        supporting_rules=verification.rule_traces,
        conflicting_rules=verification.conflicting_rule_ids,
        missing_evidence=missing_evidence,
        missing_facts=missing_facts,
        uncertainty=uncertainty,
        follow_up_questions=follow_up,
        integration_status=_integration_status(cfg),
        language=request.language,
        latency_ms=round((time.perf_counter() - started) * 1000.0, 3),
    )


@app.post("/api/verify", response_model=VerifyResponse)
def verify(
    request: VerifyRequest,
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user),
) -> VerifyResponse:
    rules = (
        request.inline_rules
        if request.inline_rules is not None
        else [verifier.record_to_schema(r) for r in db.query(PolicyRuleRecord).all()]
    )
    return verifier.verify(
        rules=rules,
        user=user,
        facts=request.facts,
        scheme=request.scheme,
        department=request.department,
        reference_date=request.reference_date,
        rule_ids=request.rule_ids,
        include_pending=False,
    )


@app.post("/api/simulate", response_model=SimulateResponse)
def simulate(
    request: SimulateRequest,
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user),
) -> SimulateResponse:
    rules = [verifier.record_to_schema(r) for r in db.query(PolicyRuleRecord).all()]
    return verifier.simulate(
        baseline_facts=request.baseline_facts,
        modified_facts=request.modified_facts,
        user=user,
        rules=rules,
        baseline_scheme=request.baseline_scheme,
        modified_scheme=request.modified_scheme,
        department=request.department,
        rule_ids=request.rule_ids,
    )


@app.post("/api/calibration/fit", response_model=CalibrationStatusResponse)
def fit_calibration(
    request: CalibrationFitRequest,
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_roles("admin")),
) -> CalibrationStatusResponse:
    result = calibrator.fit(request.alpha, request.samples)
    record = CalibrationStateRecord(
        alpha=result.alpha,
        q_hat=result.q_hat or 0.0,
        calibration_size=result.calibration_size,
        empirical_coverage=result.empirical_coverage or 0.0,
        scores_json=result.scores,
        notes=request.notes,
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return CalibrationStatusResponse(
        is_calibrated=True,
        alpha=record.alpha,
        q_hat=record.q_hat,
        calibration_size=record.calibration_size,
        empirical_coverage=record.empirical_coverage,
        notes=record.notes,
        updated_at=record.created_at,
    )


@app.get("/api/calibration/status", response_model=CalibrationStatusResponse)
def calibration_status(
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user),
) -> CalibrationStatusResponse:
    record = db.query(CalibrationStateRecord).order_by(desc(CalibrationStateRecord.created_at)).first()
    if record is None:
        return CalibrationStatusResponse(is_calibrated=False, alpha=settings.conformal_alpha)
    return CalibrationStatusResponse(
        is_calibrated=True,
        alpha=record.alpha,
        q_hat=record.q_hat,
        calibration_size=record.calibration_size,
        empirical_coverage=record.empirical_coverage,
        notes=record.notes,
        updated_at=record.created_at,
    )


@app.get("/api/knowledge-gaps", response_model=list[KnowledgeGapResponse])
def knowledge_gaps(
    limit: int = Query(default=50, ge=1, le=500),
    db: Session = Depends(get_db),
    user: UserContext = Depends(require_roles("faculty", "admin")),
) -> list[KnowledgeGapResponse]:
    rows = db.query(KnowledgeGapRecord).order_by(desc(KnowledgeGapRecord.occurrence_count), desc(KnowledgeGapRecord.last_seen_at)).limit(limit).all()
    return [
        KnowledgeGapResponse(
            id=r.id,
            query_text=r.query_text,
            user_role=r.user_role,
            scheme=r.scheme,
            department=r.department,
            reason=r.reason,
            missing_evidence=r.missing_evidence,
            occurrence_count=r.occurrence_count,
            last_seen_at=r.last_seen_at,
        )
        for r in rows
    ]


@app.post("/api/graph/resolve", response_model=GraphResolveResponse)
def resolve_graph(
    request: GraphResolveRequest,
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user),
) -> GraphResolveResponse:
    rules = [verifier.record_to_schema(r) for r in db.query(PolicyRuleRecord).all()]
    applicable = verifier.filter_applicable_rules(
        rules=rules,
        user=user,
        scheme=request.scheme or user.scheme,
        department=request.department or user.department,
        reference_date=request.reference_date,
    )
    superseded = list(dict.fromkeys(r.supersedes_rule_id for r in applicable if r.supersedes_rule_id))
    relationships = [
        {
            "rule_id": r.rule_id,
            "document_id": r.document_id,
            "supersedes_rule_id": r.supersedes_rule_id,
        }
        for r in applicable
    ]
    conflict_pairs: list[list[str]] = []
    for i, left in enumerate(applicable):
        for right in applicable[i + 1 :]:
            if str(left.effect.outcome_value).lower() != str(right.effect.outcome_value).lower():
                conflict_pairs.append([left.rule_id, right.rule_id])
    cohorts = sorted({
        f"{r.applicable_schemes or ['general']}/{r.applicable_departments or ['all']}"
        for r in applicable
    })
    return GraphResolveResponse(
        status="resolved",
        applicable_rule_ids=[r.rule_id for r in applicable],
        superseded_rule_ids=superseded,
        conflict_pairs=conflict_pairs,
        relationships=relationships,
        affected_cohorts=cohorts,
    )


@app.post("/internal/actions/suggest", response_model=ActionSuggestionResponse)
def internal_suggest_actions(
    request: ActionSuggestionRequest,
    _: None = Depends(require_internal_service_token),
) -> ActionSuggestionResponse:
    return suggest_actions(request)


@app.post("/internal/actions/draft", response_model=DraftResponse)
def internal_generate_draft(
    request: DraftRequest,
    _: None = Depends(require_internal_service_token),
) -> DraftResponse:
    return generate_draft(request)


@app.post("/internal/loan/checklist", response_model=LoanChecklistResponse)
def internal_loan_checklist(
    request: LoanChecklistRequest,
    _: None = Depends(require_internal_service_token),
) -> LoanChecklistResponse:
    return generate_checklist(request)


@app.post("/internal/loan/eligibility", response_model=LoanEligibilityResponse)
def internal_loan_eligibility(
    request: LoanEligibilityRequest,
    _: None = Depends(require_internal_service_token),
) -> LoanEligibilityResponse:
    return evaluate_loan(request)


@app.post("/internal/loan/simulate", response_model=LoanSimulationResponse)
def internal_loan_simulate(
    request: LoanSimulationRequest,
    _: None = Depends(require_internal_service_token),
) -> LoanSimulationResponse:
    return simulate_loan(request)


@app.post("/api/decision-support/actions/suggest", response_model=ActionSuggestionResponse)
def customer_suggest_actions(
    request: ActionSuggestionRequest,
    _: UserContext = Depends(get_current_user),
) -> ActionSuggestionResponse:
    return suggest_actions(request)


@app.post("/api/decision-support/actions/draft", response_model=DraftResponse)
def customer_generate_draft(
    request: DraftRequest,
    _: UserContext = Depends(get_current_user),
) -> DraftResponse:
    return generate_draft(request)


@app.post("/api/decision-support/loan/checklist", response_model=LoanChecklistResponse)
def customer_loan_checklist(
    request: LoanChecklistRequest,
    _: UserContext = Depends(get_current_user),
) -> LoanChecklistResponse:
    return generate_checklist(request)


@app.post("/api/decision-support/loan/eligibility", response_model=LoanEligibilityResponse)
def customer_loan_eligibility(
    request: LoanEligibilityRequest,
    _: UserContext = Depends(get_current_user),
) -> LoanEligibilityResponse:
    return evaluate_loan(request)


@app.post("/api/decision-support/loan/simulate", response_model=LoanSimulationResponse)
def customer_loan_simulate(
    request: LoanSimulationRequest,
    _: UserContext = Depends(get_current_user),
) -> LoanSimulationResponse:
    return simulate_loan(request)


app.mount("/", StaticFiles(directory=str(Path(__file__).parent / "static"), html=True), name="policymesh-ui")
