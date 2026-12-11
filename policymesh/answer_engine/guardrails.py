"""Banking-specific guardrails and Person 3 action suggestions."""

from __future__ import annotations

import re
from dataclasses import dataclass

_LOAN_PATTERN = re.compile(r"\b(loan|mortgage|emi|credit\s+limit|eligibility)\b", re.IGNORECASE)
_DISPUTE_PATTERN = re.compile(
    r"\b(failed\s+transaction|upi|neft|rtgs|imps|dispute|chargeback|reversed|refund|complaint)\b",
    re.IGNORECASE,
)
_KYC_PATTERN = re.compile(r"\b(kyc|know\s+your\s+customer|aadhaar|pan|account\s+opening)\b", re.IGNORECASE)
_COMPLIANCE_PATTERN = re.compile(
    r"\b(rbi|circular|regulation|compliance|ombudsman|sanction|aml|fraud)\b", re.IGNORECASE
)

_AUTONOMOUS_APPROVAL_RE = re.compile(
    r"\b(your\s+loan\s+is\s+approved|you\s+are\s+approved\s+for\s+the\s+loan|"
    r"transaction\s+has\s+been\s+reversed|complaint\s+has\s+been\s+resolved)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class GuardrailOutcome:
    """Guardrail flags, suggested actions for Person 3, and sanitized answer text."""

    answer: str
    flags: list[str]
    suggested_actions: list[str]


def apply_banking_guardrails(question: str, answer: str) -> GuardrailOutcome:
    """Enforce banking decision-support boundaries and suggest Person 3 workflows."""
    flags: list[str] = []
    actions: list[str] = []
    safe_answer = answer

    if _AUTONOMOUS_APPROVAL_RE.search(safe_answer):
        flags.append("AUTONOMOUS_DECISION_BLOCKED")
        safe_answer = (
            f"{safe_answer}\n\n"
            "Note: PolicyMesh provides preliminary policy guidance only and cannot issue "
            "final loan approvals, transaction reversals, or complaint resolutions."
        )

    if _LOAN_PATTERN.search(question):
        flags.append("LOAN_PRELIMINARY_GUIDANCE_ONLY")
        actions.append("generate_loan_checklist")

    if _DISPUTE_PATTERN.search(question):
        flags.append("TRANSACTION_DISPUTE_REQUIRES_VERIFICATION")
        actions.append("draft_dispute_complaint")

    if _KYC_PATTERN.search(question):
        flags.append("KYC_POLICY_GUIDANCE")
        actions.append("generate_kyc_checklist")

    if _COMPLIANCE_PATTERN.search(question):
        flags.append("COMPLIANCE_HUMAN_REVIEW_RECOMMENDED")

    return GuardrailOutcome(answer=safe_answer, flags=flags, suggested_actions=actions)
