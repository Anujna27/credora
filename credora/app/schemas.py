from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal

from pydantic import AliasChoices, BaseModel, Field, field_validator, model_validator

RoleType = Literal["student", "faculty", "admin"]
ApprovalStatusType = Literal["approved", "pending", "rejected", "superseded"]
VerificationStatusType = Literal["VERIFIED", "UNCERTAIN", "CONFLICT", "UNSUPPORTED"]
OperatorType = Literal["==", "!=", ">=", "<=", ">", "<", "in", "not_in"]


class UserContext(BaseModel):
    user_id: str = Field(..., min_length=1, max_length=128)
    role: RoleType
    department: str | None = Field(default=None, max_length=128)
    scheme: str | None = Field(default=None, max_length=64)
    admission_year: int | None = Field(default=None, ge=1990, le=2100)
    auth_source: str = Field(default="jwt")


class RuleCondition(BaseModel):
    field: str = Field(..., min_length=1, max_length=64, pattern=r"^[a-zA-Z_][a-zA-Z0-9_]*$")
    operator: OperatorType
    value: int | float | bool | str | list[str | int | float]
    description: str | None = None


class RuleEffect(BaseModel):
    outcome_field: str = Field(default="eligible", min_length=1, max_length=64, pattern=r"^[a-zA-Z_][a-zA-Z0-9_]*$")
    outcome_value: bool | str | int | float = True
    summary: str | None = None


class PolicyRuleIngestItem(BaseModel):
    rule_id: str = Field(..., min_length=1, max_length=128)
    document_id: str = Field(..., min_length=1, max_length=128)
    document_title: str = Field(..., min_length=1, max_length=512)
    rule_type: str = Field(default="eligibility", min_length=1, max_length=64)
    title: str = Field(..., min_length=1, max_length=512)
    description: str = Field(..., min_length=1)
    conditions: list[RuleCondition] = Field(default_factory=list)
    effect: RuleEffect = Field(default_factory=RuleEffect)
    exceptions: list[RuleCondition] = Field(default_factory=list)
    applicable_schemes: list[str] = Field(default_factory=list)
    applicable_departments: list[str] = Field(default_factory=list)
    effective_from: str | None = Field(default=None, max_length=32)
    effective_to: str | None = Field(default=None, max_length=32)
    page_number: int = Field(default=1, ge=1)
    section: str = Field(default="General", min_length=1, max_length=256)
    approval_status: ApprovalStatusType = "approved"
    allowed_roles: list[RoleType] = Field(default_factory=lambda: ["student", "faculty", "admin"])
    supersedes_rule_id: str | None = Field(default=None, max_length=128)

    @field_validator("effective_from", "effective_to")
    @classmethod
    def validate_iso_date(cls, value: str | None) -> str | None:
        if value is not None and value != "":
            date.fromisoformat(value)
        return value or None


class ChunkIngestItem(BaseModel):
    chunk_id: str = Field(..., min_length=1, max_length=128)
    document_id: str = Field(..., min_length=1, max_length=128)
    document_title: str = Field(..., min_length=1, max_length=512)
    text: str = Field(..., min_length=1)
    page_number: int = Field(default=1, ge=1)
    section: str = Field(default="General", min_length=1, max_length=256)
    clause_id: str | None = Field(default=None, max_length=128)
    scheme: str | None = Field(default=None, max_length=64)
    department: str | None = Field(default=None, max_length=128)
    effective_from: str | None = Field(default=None, max_length=32)
    effective_to: str | None = Field(default=None, max_length=32)
    approval_status: ApprovalStatusType = "approved"
    allowed_roles: list[RoleType] = Field(default_factory=lambda: ["student", "faculty", "admin"])
    allowed_departments: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("effective_from", "effective_to")
    @classmethod
    def validate_iso_date(cls, value: str | None) -> str | None:
        if value is not None and value != "":
            date.fromisoformat(value)
        return value or None


class DocumentIngestRequest(BaseModel):
    document_id: str = Field(..., min_length=1, max_length=128)
    title: str = Field(..., min_length=1, max_length=512)
    version: str = Field(default="1.0", max_length=64)
    source_uri: str | None = Field(default=None, max_length=1024)
    allowed_roles: list[RoleType] = Field(default_factory=lambda: ["student", "faculty", "admin"])
    allowed_departments: list[str] = Field(default_factory=list)
    allowed_schemes: list[str] = Field(default_factory=list)
    effective_from: str | None = Field(default=None, max_length=32)
    effective_to: str | None = Field(default=None, max_length=32)
    approval_status: ApprovalStatusType = "approved"
    metadata: dict[str, Any] = Field(default_factory=dict)
    chunks: list[ChunkIngestItem] = Field(default_factory=list)
    rules: list[PolicyRuleIngestItem] = Field(default_factory=list)


class ChunksBatchIngestRequest(BaseModel):
    chunks: list[ChunkIngestItem] = Field(..., min_length=1)


class RulesBatchIngestRequest(BaseModel):
    rules: list[PolicyRuleIngestItem] = Field(..., min_length=1)


class IngestResponse(BaseModel):
    status: str
    documents_upserted: int = 0
    chunks_indexed: int = 0
    rules_upserted: int = 0
    qdrant_collection: str


class Citation(BaseModel):
    chunk_id: str
    document_id: str
    document_title: str
    page_number: int
    section: str
    clause_id: str | None = None
    snippet: str
    retrieval_score: float
    dense_score: float
    sparse_score: float
    effective_from: str | None = None
    effective_to: str | None = None
    approval_status: str


class RuleEvaluationTrace(BaseModel):
    rule_id: str
    title: str
    document_id: str
    document_title: str
    page_number: int
    section: str
    status: Literal["PASSED", "FAILED", "EXEMPTED", "MISSING_INPUTS", "CONFLICT", "NOT_APPLICABLE"]
    evaluated_conditions: list[str] = Field(default_factory=list)
    failed_conditions: list[str] = Field(default_factory=list)
    missing_inputs: list[str] = Field(default_factory=list)
    effect_summary: str | None = None


class UncertaintyInfo(BaseModel):
    is_calibrated: bool
    calibrated_confidence: float | None = None
    nonconformity_score: float
    conformal_threshold_q_hat: float | None = None
    target_coverage: float
    prediction_set: list[VerificationStatusType]
    calibration_size: int = 0
    explanation: str


class AskContext(BaseModel):
    admission_year: int | None = Field(default=None, ge=1990, le=2100)
    scheme: str | None = Field(default=None, max_length=64)
    department: str | None = Field(default=None, max_length=128)
    reference_date: str | None = Field(default=None, max_length=32)
    facts: dict[str, int | float | bool | str] = Field(default_factory=dict)
    include_pending_for_admin: bool = False

    @field_validator("reference_date")
    @classmethod
    def validate_ref_date(cls, value: str | None) -> str | None:
        if value is not None and value != "":
            date.fromisoformat(value)
        return value or None


class AskRequest(BaseModel):
    query: str = Field(..., min_length=3, max_length=2000)
    context: AskContext = Field(default_factory=AskContext)
    top_k: int = Field(default=6, ge=1, le=20)
    language: str = Field(default="en", max_length=16)
    conversation_id: str | None = Field(default=None, max_length=128)


class AskResponse(BaseModel):
    request_id: str
    query: str
    answer: str
    verification_status: VerificationStatusType
    abstained: bool
    abstention_reason: str | None = None
    citations: list[Citation] = Field(default_factory=list)
    supporting_rules: list[RuleEvaluationTrace] = Field(default_factory=list)
    conflicting_rules: list[str] = Field(default_factory=list)
    missing_evidence: list[str] = Field(default_factory=list)
    missing_facts: list[str] = Field(default_factory=list)
    uncertainty: UncertaintyInfo
    follow_up_questions: list[str] = Field(default_factory=list)
    integration_status: dict[str, str] = Field(default_factory=dict)
    language: str = "en"
    latency_ms: float


class VerifyRequest(BaseModel):
    facts: dict[str, int | float | bool | str] = Field(default_factory=dict)
    scheme: str | None = Field(default=None, max_length=64)
    department: str | None = Field(default=None, max_length=128)
    admission_year: int | None = Field(default=None, ge=1990, le=2100)
    reference_date: str | None = Field(default=None, max_length=32)
    rule_ids: list[str] | None = None
    inline_rules: list[PolicyRuleIngestItem] | None = None


class VerifyResponse(BaseModel):
    verification_status: VerificationStatusType
    z3_status: Literal["SAT", "UNSAT", "CONFLICT", "INCOMPLETE", "NO_RULES"]
    overall_outcome: dict[str, Any] = Field(default_factory=dict)
    rule_traces: list[RuleEvaluationTrace] = Field(default_factory=list)
    conflicting_rule_ids: list[str] = Field(default_factory=list)
    missing_facts: list[str] = Field(default_factory=list)
    explanation: str


class SimulateRequest(BaseModel):
    baseline_facts: dict[str, int | float | bool | str] = Field(default_factory=dict)
    modified_facts: dict[str, int | float | bool | str] = Field(default_factory=dict)
    baseline_scheme: str | None = Field(default=None, max_length=64)
    modified_scheme: str | None = Field(default=None, max_length=64)
    department: str | None = Field(default=None, max_length=128)
    admission_year: int | None = Field(default=None, ge=1990, le=2100)
    rule_ids: list[str] | None = None


class SimulateResponse(BaseModel):
    is_hypothetical: bool = True
    disclaimer: str = "Hypothetical simulation using verified institutional rules; not an official student record decision."
    baseline: VerifyResponse
    modified: VerifyResponse
    outcome_changed: bool
    differences: list[str] = Field(default_factory=list)


class CalibrationSample(BaseModel):
    nonconformity_score: float = Field(..., ge=0.0, le=1.0)
    is_correct: bool


class CalibrationFitRequest(BaseModel):
    alpha: float = Field(default=0.10, gt=0.0, lt=1.0)
    samples: list[CalibrationSample] = Field(..., min_length=5)
    notes: str | None = None


class CalibrationStatusResponse(BaseModel):
    is_calibrated: bool
    alpha: float
    q_hat: float | None = None
    calibration_size: int = 0
    empirical_coverage: float | None = None
    notes: str | None = None
    updated_at: datetime | None = None


class KnowledgeGapResponse(BaseModel):
    id: int
    query_text: str
    user_role: str
    scheme: str | None = None
    department: str | None = None
    reason: str
    missing_evidence: list[str]
    occurrence_count: int
    last_seen_at: datetime


class GraphResolveRequest(BaseModel):
    scheme: str | None = None
    admission_year: int | None = None
    department: str | None = None
    reference_date: str | None = None
    query: str | None = None


class GraphResolveResponse(BaseModel):
    status: str
    applicable_rule_ids: list[str] = Field(default_factory=list)
    superseded_rule_ids: list[str] = Field(default_factory=list)
    conflict_pairs: list[list[str]] = Field(default_factory=list)
    relationships: list[dict[str, Any]] = Field(default_factory=list)
    affected_cohorts: list[str] = Field(default_factory=list)


class PolicyCitation(BaseModel):
    document_id: str | None = None
    title: str = Field(..., min_length=1, validation_alias=AliasChoices("title", "document_title"))
    page_number: int | None = Field(default=None, ge=1, validation_alias=AliasChoices("page_number", "page"))
    section: str | None = None
    snippet: str | None = Field(default=None, validation_alias=AliasChoices("snippet", "quoted_passage"))
    chunk_id: str | None = None
    document_version: str | None = None
    source_uri: str | None = None


class RAGContext(BaseModel):
    answer: str = ""
    citations: list[PolicyCitation] = Field(default_factory=list)
    policy_criteria: list[dict[str, Any]] = Field(default_factory=list)
    retrieved: bool = True
    limitations: list[str] = Field(default_factory=list)
    state: str | None = None
    evidence_status: str | None = None
    confidence_label: str | None = None
    missing_information: list[str] = Field(default_factory=list)
    conflicting_evidence: list[dict[str, Any]] = Field(default_factory=list)
    suggested_actions: list[str] = Field(default_factory=list)
    guardrail_flags: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def preserve_answer_limitations(self) -> "RAGContext":
        if self.state == "UNSUPPORTED" or self.evidence_status == "INSUFFICIENT":
            self.retrieved = False
            self.limitations.append("The answer engine reported insufficient supporting evidence.")
        if self.missing_information:
            self.limitations.extend(self.missing_information)
        if self.conflicting_evidence:
            self.limitations.append("The answer engine reported conflicting policy evidence.")
        if self.guardrail_flags:
            self.limitations.extend(self.guardrail_flags)
        self.limitations = list(dict.fromkeys(self.limitations))
        return self


class ActionSuggestionRequest(BaseModel):
    query: str = Field(..., min_length=3, max_length=2000)
    rag_answer: str | None = Field(default=None, max_length=10000)
    rag_context: RAGContext | None = None

    @field_validator("query")
    @classmethod
    def strip_query(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 3:
            raise ValueError("Query must contain at least 3 non-whitespace characters.")
        return value


class ActionSuggestion(BaseModel):
    action_id: str
    title: str
    description: str
    reason: str
    draft_type: str | None = None


class ActionSuggestionResponse(BaseModel):
    query: str
    suggestions: list[ActionSuggestion]
    citations: list[PolicyCitation]
    limitations: list[str] = Field(default_factory=list)


ChecklistType = Literal["loan_application", "account_opening", "kyc", "banking_service"]
DraftType = Literal[
    "upi_complaint",
    "bank_grievance_email",
    "escalation_email",
    "loan_enquiry_email",
    "account_service_request",
]


class ChecklistItem(BaseModel):
    name: str
    requirement: Literal["mandatory", "conditional", "not_assessed"]
    reason: str
    source: PolicyCitation | None = None
    completed: bool = False


class LoanChecklistRequest(BaseModel):
    checklist_type: ChecklistType = "loan_application"
    customer_request: str = Field(default="", max_length=2000)
    rag_answer: str | None = Field(default=None, max_length=10000)
    rag_context: RAGContext | None = None
    completed_documents: list[str] = Field(default_factory=list)


class LoanChecklistResponse(BaseModel):
    checklist_type: ChecklistType
    title: str
    items: list[ChecklistItem]
    missing_documents: list[str]
    citations: list[PolicyCitation]
    limitations: list[str] = Field(default_factory=list)


class DraftDetails(BaseModel):
    transaction_date: date | None = None
    transaction_reference: str | None = Field(default=None, max_length=128)
    amount: float | None = Field(default=None, ge=0)
    receiver_details: str | None = Field(default=None, max_length=512)
    bank_name: str | None = Field(default=None, max_length=128)
    customer_name: str | None = Field(default=None, max_length=128)
    account_reference: str | None = Field(default=None, max_length=128)
    subject: str | None = Field(default=None, max_length=256)
    issue_description: str | None = Field(default=None, max_length=4000)
    desired_resolution: str | None = Field(default=None, max_length=2000)


class DraftRequest(BaseModel):
    draft_type: DraftType
    rag_answer: str | None = Field(default=None, max_length=10000)
    rag_context: RAGContext | None = None
    details: DraftDetails = Field(default_factory=DraftDetails)
    edited_content: str | None = Field(default=None, max_length=12000)
    customer_confirmed: bool = False


class DraftResponse(BaseModel):
    draft_type: DraftType
    draft: str
    missing_fields: list[str] = Field(default_factory=list)
    ready_to_finalize: bool = False
    citations: list[PolicyCitation]
    editable: bool = True
    review_required: bool = True
    confirmed: bool = False
    limitations: list[str] = Field(default_factory=list)


class LoanEligibilityRequest(BaseModel):
    monthly_income: float | None = Field(default=None, ge=0)
    employment_type: str | None = Field(default=None, max_length=128)
    existing_obligations: float | None = Field(default=None, ge=0)
    requested_loan_amount: float | None = Field(default=None, ge=0)
    loan_tenure_months: int | None = Field(default=None, ge=1, le=600)
    rag_answer: str | None = Field(default=None, max_length=10000)
    rag_context: RAGContext | None = None


class EligibilityCriterion(BaseModel):
    name: str
    status: Literal["SATISFIED", "MISSING", "NOT MET", "NOT ASSESSED"]
    explanation: str
    supplied_value: Any | None = None
    required_value: Any | None = None
    citations: list[PolicyCitation] = Field(default_factory=list)


class LoanEligibilityResponse(BaseModel):
    criteria: list[EligibilityCriterion]
    missing_information: list[str]
    suggested_documents: list[str]
    citations: list[PolicyCitation]
    disclaimer: str = (
        "This is guidance based on documented policy information, not an actual loan approval or rejection."
    )
    limitations: list[str] = Field(default_factory=list)


class LoanSimulationRequest(BaseModel):
    baseline: LoanEligibilityRequest
    modified: LoanEligibilityRequest
    annual_interest_rate: float | None = Field(default=None, ge=0, le=100)
    annual_interest_rate_source: PolicyCitation | None = None


class LoanSimulationResponse(BaseModel):
    is_hypothetical: bool = True
    disclaimer: str = (
        "These results are illustrative simulations based on available policy conditions. "
        "They are not an actual loan approval, rejection or financial commitment by the bank."
    )
    baseline: LoanEligibilityResponse
    modified: LoanEligibilityResponse
    conditions_changed: list[str]
    indicative_emi: float | None = None
    modified_indicative_emi: float | None = None
    emi_source: PolicyCitation | None = None
    emi_disclaimer: str | None = None


class HealthResponse(BaseModel):
    status: str
    service: str
    version: str
    qdrant_mode: str
    qdrant_points: int
    z3_available: bool
    llm_provider: str
    embedding_provider: str
    auth_mode: str
    integrations: dict[str, str]
