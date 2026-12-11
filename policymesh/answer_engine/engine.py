"""Core orchestrator for Person 2's Answer Generation and Trust Engine."""

from __future__ import annotations

import logging
from dataclasses import replace
from typing import Any

from .citations import detect_unsupported_numeric_claims, validate_citations
from .claim_validation import validate_answer_claims
from .config import AnswerEngineConfig
from .evidence import assess_evidence
from .evidence_verifier import verify_evidence
from .guardrails import apply_banking_guardrails
from .llm_client import LLMClient, LLMError, create_llm_client
from .prompts import SYSTEM_PROMPT, build_user_prompt
from .retrieval_client import HttpRetrievalClient, RetrievalClient, RetrievalError
from .schemas import (
    AnswerRequest,
    AnswerResponse,
    AskRequest,
    ConfidenceLabel,
    ConflictingEvidence,
    EvidenceStatus,
    ResponseState,
    RetrievedChunk,
)
from .temporal import assess_temporal_applicability

logger = logging.getLogger(__name__)


def _parse_conflicts(
    raw_conflicts: Any,
    chunks_by_id: dict[str, RetrievedChunk],
) -> list[ConflictingEvidence]:
    if not isinstance(raw_conflicts, list):
        return []
    parsed: list[ConflictingEvidence] = []
    for item in raw_conflicts:
        if not isinstance(item, dict):
            continue
        topic = str(item.get("topic", "")).strip() or "Policy conflict"
        claims = [str(c).strip() for c in item.get("claims", []) if str(c).strip()]
        chunk_ids = [
            str(cid).strip()
            for cid in item.get("chunk_ids", [])
            if str(cid).strip() in chunks_by_id
        ]
        if claims or chunk_ids:
            parsed.append(ConflictingEvidence(topic=topic, claims=claims, chunk_ids=chunk_ids))
    return parsed


class AnswerEngine:
    """Answer Generation & Trust Engine for PolicyMesh."""

    def __init__(
        self,
        config: AnswerEngineConfig | None = None,
        llm_client: LLMClient | None = None,
        retrieval_client: RetrievalClient | None = None,
    ) -> None:
        self._config = config or AnswerEngineConfig.from_env()
        self._llm = llm_client or create_llm_client(self._config)
        self._retrieval = retrieval_client or HttpRetrievalClient(self._config)

    def ask_with_retrieval(
        self,
        request: AskRequest,
        verified_user_role: str = "customer",
    ) -> AnswerResponse:
        """Call Person 1's /internal/retrieve and generate a grounded answer.

        Never trusts client-supplied user_role; uses server-verified role only.
        """
        try:
            retrieval_result = self._retrieval.retrieve(
                query=request.question,
                user_role=verified_user_role,
                top_k=request.top_k,
                filters={},
            )
        except RetrievalError as exc:
            logger.error("Retrieval failed: %s", exc)
            return AnswerResponse(
                answer=(
                    "The policy retrieval service is temporarily unavailable. "
                    "Please try again later."
                ),
                state=ResponseState.UNSUPPORTED,
                evidence_status=EvidenceStatus.INSUFFICIENT,
                confidence_label=ConfidenceLabel.INSUFFICIENT,
                citations=[],
                missing_information=["Unable to retrieve policy evidence due to service error."],
                conflicting_evidence=[],
                uncertainty=str(exc),
                follow_up_questions=[],
                suggested_actions=[],
                guardrail_flags=["RETRIEVAL_SERVICE_ERROR"],
                policy_version_notes=[],
                answer_mode=request.answer_mode,
            )

        answer_req = AnswerRequest(
            question=request.question,
            conversation_id=request.conversation_id,
            answer_mode=request.answer_mode,
            customer_context=request.customer_context,
            retrieved_chunks=retrieval_result.chunks,
            conversation_history=request.conversation_history,
            reference_date=request.reference_date,
        )
        response = self.generate_answer(answer_req, caller_is_trusted=True)
        if retrieval_result.malformed_count > 0:
            response.guardrail_flags.append("MALFORMED_RETRIEVAL_CHUNK")
        return response

    def generate_answer(
        self,
        request: AnswerRequest,
        caller_is_trusted: bool = True,
    ) -> AnswerResponse:
        """Generate a grounded, cited, guardrail-checked banking answer.

        Authorization must be enforced by the trusted backend before evidence reaches
        the answer engine. When caller_is_trusted is False, client-supplied
        is_authorized=True flags are never trusted.
        """
        guardrail_flags: list[str] = []

        # 1. Enforce authorization boundary: never allow unauthorized chunks into prompts.
        authorized_chunks: list[RetrievedChunk] = []
        unauthorized_count = 0
        for chunk in request.retrieved_chunks:
            if caller_is_trusted and chunk.is_authorized:
                authorized_chunks.append(chunk)
            else:
                unauthorized_count += 1

        if unauthorized_count:
            guardrail_flags.append("UNAUTHORIZED_EVIDENCE_FILTERED")
            logger.warning("Filtered %d unauthorized chunk(s) at integration boundary.", unauthorized_count)

        # 2. Temporal & policy version assessment.
        temporal = assess_temporal_applicability(
            chunks=authorized_chunks,
            question=request.question,
            reference_date=request.reference_date,
        )

        # 3. Grounded refusal when no applicable authorized evidence exists.
        if not temporal.applicable_chunks:
            missing = ["Applicable authorized banking policy documents for the requested period."]
            follow_ups = [
                "Could you clarify the specific product, policy name, or effective year you are asking about?"
            ]
            answer_text = (
                "I cannot verify an answer because there is insufficient authorized and "
                "temporally applicable policy evidence in the retrieved records."
            )
            if temporal.superseded_chunks:
                answer_text += " Only superseded policy versions were found for the target date."
            guardrail = apply_banking_guardrails(request.question, answer_text)
            return AnswerResponse(
                answer=guardrail.answer,
                state=ResponseState.UNSUPPORTED,
                evidence_status=EvidenceStatus.INSUFFICIENT,
                confidence_label=ConfidenceLabel.INSUFFICIENT,
                citations=[],
                missing_information=missing,
                conflicting_evidence=[],
                uncertainty="No applicable authorized evidence was retrieved.",
                follow_up_questions=follow_ups,
                suggested_actions=guardrail.suggested_actions,
                guardrail_flags=guardrail_flags + guardrail.flags,
                policy_version_notes=temporal.version_notes,
                answer_mode=request.answer_mode,
            )

        # 4. Conservative evidence verification after RBAC and temporal filtering.
        verification = verify_evidence(request.question, temporal.applicable_chunks)
        if not verification.supported:
            guardrail = apply_banking_guardrails(
                request.question,
                "I cannot verify an answer because the retrieved passages do not sufficiently support the question.",
            )
            return AnswerResponse(
                answer=guardrail.answer,
                state=ResponseState.UNSUPPORTED,
                evidence_status=EvidenceStatus.INSUFFICIENT,
                confidence_label=ConfidenceLabel.INSUFFICIENT,
                citations=[],
                missing_information=["Directly supporting authorized policy evidence."],
                conflicting_evidence=[],
                uncertainty="Evidence was irrelevant, contradictory, or insufficient.",
                follow_up_questions=["Could you provide more details about the specific banking service or policy?"],
                suggested_actions=guardrail.suggested_actions,
                guardrail_flags=guardrail_flags + guardrail.flags + ["EVIDENCE_RELEVANCE_REJECTED"],
                policy_version_notes=temporal.version_notes,
                answer_mode=request.answer_mode,
            )
        temporal = replace(temporal, applicable_chunks=[item.chunk for item in verification.supported])

        # 5. Pre-LLM refusal if all retrieved chunks fall below minimum relevance.
        max_score = max(c.retrieval_score for c in temporal.applicable_chunks)
        if max_score < self._config.min_retrieval_score:
            guardrail = apply_banking_guardrails(
                request.question,
                "I cannot verify an answer because the retrieved policy passages do not "
                "sufficiently match your question.",
            )
            return AnswerResponse(
                answer=guardrail.answer,
                state=ResponseState.UNSUPPORTED,
                evidence_status=EvidenceStatus.INSUFFICIENT,
                confidence_label=ConfidenceLabel.INSUFFICIENT,
                citations=[],
                missing_information=["Relevant policy passages matching the customer's question."],
                conflicting_evidence=[],
                uncertainty="Retrieved passages fell below minimum relevance threshold.",
                follow_up_questions=[
                    "Could you provide more details about the specific banking service or policy?"
                ],
                suggested_actions=guardrail.suggested_actions,
                guardrail_flags=guardrail_flags + guardrail.flags,
                policy_version_notes=temporal.version_notes,
                answer_mode=request.answer_mode,
            )

        # 6. Call LLM with untrusted-evidence delimiters.
        user_prompt = build_user_prompt(
            question=request.question,
            chunks=temporal.applicable_chunks,
            answer_mode=request.answer_mode,
            customer_context=request.customer_context,
            conversation_history=request.conversation_history,
        )

        try:
            llm_output = self._llm.generate_json(SYSTEM_PROMPT, user_prompt)
        except LLMError as exc:
            logger.error("LLM generation failed: %s", exc)
            return AnswerResponse(
                answer=(
                    "The answer generation service is temporarily unavailable. "
                    "Please try again or consult a bank representative."
                ),
                state=ResponseState.PROVIDER_ERROR,
                evidence_status=EvidenceStatus.INSUFFICIENT,
                confidence_label=ConfidenceLabel.INSUFFICIENT,
                citations=[],
                missing_information=["Unable to generate a verified response due to service error."],
                conflicting_evidence=[],
                uncertainty=str(exc),
                follow_up_questions=[],
                suggested_actions=[],
                guardrail_flags=guardrail_flags + ["LLM_SERVICE_ERROR"],
                policy_version_notes=temporal.version_notes,
                answer_mode=request.answer_mode,
            )

        # 6. Validate citations and parse structured fields.
        chunks_by_id = {c.chunk_id: c for c in temporal.applicable_chunks}
        citation_result = validate_citations(llm_output.get("citations"), chunks_by_id)
        if citation_result.rejected_count > 0:
            guardrail_flags.append("INVALID_CITATIONS_REJECTED")

        missing_info = [
            str(item).strip()
            for item in llm_output.get("missing_information", [])
            if str(item).strip()
        ] if isinstance(llm_output.get("missing_information"), list) else []

        follow_ups = [
            str(item).strip()
            for item in llm_output.get("follow_up_questions", [])
            if str(item).strip()
        ] if isinstance(llm_output.get("follow_up_questions"), list) else []

        conflicts = _parse_conflicts(llm_output.get("conflicting_evidence"), chunks_by_id)
        raw_answer = str(llm_output.get("answer", "")).strip()
        if not raw_answer:
            raw_answer = "I could not generate a verified answer from the retrieved policy passages."

        unsupported_claims = detect_unsupported_numeric_claims(
            raw_answer,
            citation_result.valid_citations,
            chunks_by_id,
            question=request.question,
        )
        if unsupported_claims:
            guardrail_flags.append("UNSUPPORTED_CLAIM_DETECTED")
            missing_info.append(
                f"Unverified numeric/policy claim(s) not found in cited evidence: {', '.join(unsupported_claims)}"
            )

        claim_validation = validate_answer_claims(
            raw_answer,
            citation_result.valid_citations,
            chunks_by_id,
            question=request.question,
        )
        original_answer_guardrail = apply_banking_guardrails(request.question, raw_answer)
        if claim_validation.unsupported_claims:
            guardrail_flags.append("UNSUPPORTED_CLAIMS_REJECTED")
            missing_info.append(
                "Unsupported generated claim(s): " + "; ".join(claim_validation.unsupported_claims)
            )
            # Do not splice independently validated fragments back into a
            # compound model sentence: clause boundaries are not reliable
            # enough to guarantee coherence or complete grounding.
            raw_answer = "I cannot verify the generated policy claims from the retrieved evidence."
            guardrail_flags.extend(original_answer_guardrail.flags)

        # 7. Assess evidence sufficiency.
        evidence = assess_evidence(
            applicable_chunks=temporal.applicable_chunks,
            valid_citation_count=len(citation_result.valid_citations),
            rejected_citation_count=citation_result.rejected_count,
            missing_information=missing_info,
            conflicting_evidence=conflicts,
            config=self._config,
        )

        # 8. Apply banking guardrails.
        guardrail = apply_banking_guardrails(request.question, raw_answer)

        uncertainty = llm_output.get("uncertainty")
        uncertainty_str = str(uncertainty).strip() if uncertainty is not None else None
        if uncertainty_str == "":
            uncertainty_str = None

        return AnswerResponse(
            answer=guardrail.answer,
            state=evidence.state,
            evidence_status=evidence.evidence_status,
            confidence_label=evidence.confidence_label,
            citations=citation_result.valid_citations,
            missing_information=missing_info,
            conflicting_evidence=conflicts,
            uncertainty=uncertainty_str,
            follow_up_questions=follow_ups,
            suggested_actions=guardrail.suggested_actions,
            guardrail_flags=guardrail_flags + guardrail.flags,
            policy_version_notes=temporal.version_notes,
            answer_mode=request.answer_mode,
        )
