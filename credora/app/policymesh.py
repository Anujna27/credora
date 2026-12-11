"""PolicyMesh Person 3 automation and customer decision-support helpers."""

from __future__ import annotations

from typing import Any

from pydantic import ValidationError

from app.schemas import (
    ActionSuggestion,
    ActionSuggestionRequest,
    ActionSuggestionResponse,
    ChecklistItem,
    DraftRequest,
    DraftResponse,
    EligibilityCriterion,
    LoanChecklistRequest,
    LoanChecklistResponse,
    LoanEligibilityRequest,
    LoanEligibilityResponse,
    LoanSimulationRequest,
    LoanSimulationResponse,
    PolicyCitation,
    RAGContext,
)


def _rag_context(rag_answer: str | None, rag_context: RAGContext | None) -> RAGContext:
    context = rag_context or RAGContext(answer=rag_answer or "", retrieved=bool(rag_answer))
    if rag_answer and not context.answer:
        context.answer = rag_answer
    return context


def suggest_actions(request: ActionSuggestionRequest) -> ActionSuggestionResponse:
    context = _rag_context(request.rag_answer, request.rag_context)
    text = f"{request.query} {context.answer}".lower()
    suggestions: list[ActionSuggestion] = []

    if any(word in text for word in ("upi", "deduct", "receiver", "transaction", "failed", "pending")):
        suggestions.append(ActionSuggestion(
            action_id="generate_upi_complaint",
            title="Generate UPI complaint",
            description="Create an editable complaint draft using the transaction information you provide.",
            reason="The query concerns a deducted or incomplete digital transaction.",
            draft_type="upi_complaint",
        ))
    if any(word in text for word in ("loan", "borrow", "emi", "credit")):
        suggestions.append(ActionSuggestion(
            action_id="loan_document_checklist",
            title="Prepare loan application checklist",
            description="Review documented information and documents needed for a loan enquiry.",
            reason="The query mentions a loan or credit requirement.",
            draft_type="loan_enquiry_email",
        ))
    if any(word in text for word in ("account", "opening", "open an account", "new account")):
        suggestions.append(ActionSuggestion(
            action_id="account_opening_checklist",
            title="Review account-opening requirements",
            description="Create a checklist of account-opening documents and conditional items.",
            reason="The query concerns opening or servicing an account.",
            draft_type="account_service_request",
        ))
    if any(word in text for word in ("kyc", "identity", "address proof", "verification")):
        suggestions.append(ActionSuggestion(
            action_id="kyc_checklist",
            title="Generate KYC document checklist",
            description="Review the KYC documents identified in the available policy context.",
            reason="The query mentions identity or verification requirements.",
        ))
    if any(word in text for word in ("grievance", "complaint", "escalation", "issue", "problem")):
        suggestions.append(ActionSuggestion(
            action_id="bank_grievance",
            title="Draft bank grievance",
            description="Prepare an editable grievance or escalation email.",
            reason="The query requests help resolving a banking issue.",
            draft_type="bank_grievance_email",
        ))

    for action in context.suggested_actions:
        normalized = action.strip()
        lowered = normalized.lower()
        if "upi" in lowered or "transaction" in lowered:
            title, draft_type = "Generate UPI complaint", "upi_complaint"
        elif any(term in lowered for term in ("grievance", "complaint", "escalat")):
            title, draft_type = "Draft bank grievance", "bank_grievance_email"
        elif "loan" in lowered:
            title, draft_type = "Prepare loan application checklist", "loan_enquiry_email"
        else:
            continue
        if not any(item.title == title for item in suggestions):
            suggestions.append(ActionSuggestion(
                action_id=f"rag_action_{len(suggestions) + 1}",
                title=title,
                description=normalized,
                reason="Suggested by the supplied RAG answer.",
                draft_type=draft_type,
            ))

    limitations = list(context.limitations)
    if not context.citations:
        limitations.append("No authoritative policy citations were supplied, so the actions are not policy determinations.")
    if not suggestions:
        limitations.append("No specific banking action matched the query and supplied RAG suggestions.")
    return ActionSuggestionResponse(
        query=request.query,
        suggestions=suggestions,
        citations=context.citations,
        limitations=list(dict.fromkeys(limitations)),
    )


CHECKLIST_FALLBACKS = {
    "loan_application": [
        ("Loan application form", "mandatory", "An application form may be requested; confirm the current requirement with the bank."),
        ("Identity document", "mandatory", "An identity document may be requested; verify acceptable documents with the bank."),
        ("Income and employment evidence", "conditional", "May be requested depending on the applicable documented loan policy."),
    ],
    "account_opening": [
        ("Account application form", "mandatory", "An application form may be requested; confirm the current requirement with the bank."),
        ("Identity document", "mandatory", "An identity document may be requested; verify acceptable documents with the bank."),
        ("Address evidence", "conditional", "May be requested if address verification is needed under the applicable policy."),
    ],
    "kyc": [
        ("Identity document", "mandatory", "An identity document may be requested; verify acceptable documents with the bank."),
        ("Address document", "conditional", "May be requested when address verification is needed."),
    ],
    "banking_service": [
        ("Service request form or reference", "mandatory", "A request form or reference may be requested; confirm the applicable procedure."),
        ("Relevant transaction or account reference", "conditional", "May be requested when necessary to identify the issue."),
    ],
}


def generate_checklist(request: LoanChecklistRequest) -> LoanChecklistResponse:
    context = _rag_context(request.rag_answer, request.rag_context)
    items: list[ChecklistItem] = []
    citations = context.citations

    documented_documents: list[dict[str, Any]] = []
    for criterion in context.policy_criteria:
        field = str(criterion.get("field") or criterion.get("name") or "").lower()
        if "document" in field or criterion.get("document") is not None:
            documented_documents.append(criterion)

    if documented_documents:
        for criterion in documented_documents:
            name = str(criterion.get("document") or criterion.get("name") or "Document")
            requirement = criterion.get("requirement", "conditional")
            if requirement not in {"mandatory", "conditional"}:
                requirement = "conditional"
            source = None
            if criterion.get("source"):
                source = PolicyCitation.model_validate(criterion["source"])
            items.append(ChecklistItem(
                name=name,
                requirement=requirement,
                reason=str(criterion.get("reason") or "Listed in the supplied policy context."),
                source=source,
            ))
    else:
        for name, requirement, reason in CHECKLIST_FALLBACKS[request.checklist_type]:
            items.append(ChecklistItem(
                name=name,
                requirement="not_assessed",
                reason=f"{reason} This item has not been confirmed by an authoritative policy citation.",
            ))

    completed = {name.strip().lower() for name in request.completed_documents}
    for item in items:
        item.completed = item.name.strip().lower() in completed

    missing = [item.name for item in items if not item.completed]
    limitations = list(context.limitations)
    if not citations:
        limitations.append(
            "No authoritative policy citations were supplied. All fallback items are marked not assessed and must be confirmed with the bank."
        )

    title = {
        "loan_application": "Loan Application Document Checklist",
        "account_opening": "Account-Opening Document Checklist",
        "kyc": "KYC Document Checklist",
        "banking_service": "Banking Service-Request Checklist",
    }[request.checklist_type]
    return LoanChecklistResponse(
        checklist_type=request.checklist_type,
        title=title,
        items=items,
        missing_documents=missing,
        citations=citations,
        limitations=list(dict.fromkeys(limitations)),
    )


def generate_draft(request: DraftRequest) -> DraftResponse:
    context = _rag_context(request.rag_answer, request.rag_context)
    details = request.details
    missing: list[str] = []

    if request.draft_type == "upi_complaint":
        if not details.transaction_date:
            missing.append("transaction_date")
        if not details.transaction_reference:
            missing.append("transaction_reference")
        if details.amount is None:
            missing.append("amount")

        lines = [
            "Subject: Complaint regarding failed UPI transaction",
            "",
            "Dear Customer Support Team,"
        ]
        issue = details.issue_description or "I request review of a UPI transaction that was debited without confirmation of receipt by the receiver."
        lines.append(issue)
        lines.append("")
        lines.append("Transaction details:")
        lines.append(f"- Transaction date: {details.transaction_date or '[TO BE PROVIDED]'}")
        lines.append(f"- Transaction reference number: {details.transaction_reference or '[TO BE PROVIDED]'}")
        lines.append(f"- Amount: {details.amount if details.amount is not None else '[TO BE PROVIDED]'}")
        if details.receiver_details:
            lines.append(f"- Receiver details: {details.receiver_details}")
        if details.bank_name:
            lines.append(f"- Bank name: {details.bank_name}")
        lines.extend([
            "",
            f"Requested action: {details.desired_resolution or 'Please investigate the transaction and advise on the documented dispute procedure.'}",
            "",
            "Sincerely,"
            if details.customer_name
            else "Sincerely,",
        ])
        if details.customer_name:
            lines.append(details.customer_name)
        draft = "\n".join(lines)
    else:
        subject_labels = {
            "bank_grievance_email": "Bank grievance",
            "escalation_email": "Escalation request",
            "loan_enquiry_email": "Loan enquiry",
            "account_service_request": "Account-related service request",
        }
        if not details.issue_description:
            missing.append("issue_description")
        if not details.desired_resolution:
            missing.append("desired_resolution")
        subject = details.subject or subject_labels[request.draft_type]
        lines = [
            f"Subject: {subject}",
            "",
            "Dear Sir/Madam,"
        ]
        lines.append(details.issue_description or "[Please describe the issue]")
        lines.extend([
            "",
            f"Requested action: {details.desired_resolution or '[Please state the requested resolution]'}",
            "",
            "Sincerely,"
            if details.customer_name
            else "Sincerely,",
        ])
        if details.account_reference:
            lines.extend(["", f"Account/reference: {details.account_reference}"])
        if details.customer_name:
            lines.append(details.customer_name)
        draft = "\n".join(lines)

    if request.edited_content:
        draft = request.edited_content

    limitations = list(context.limitations)
    if not context.citations:
        limitations.append("No authoritative policy citations were supplied; this draft is an editable communication template, not a policy interpretation.")

    return DraftResponse(
        draft_type=request.draft_type,
        draft=draft,
        missing_fields=missing,
        ready_to_finalize=not missing,
        citations=context.citations,
        editable=True,
        review_required=True,
        confirmed=request.customer_confirmed and not missing,
        limitations=list(dict.fromkeys(limitations)),
    )


def _criterion_source(criterion: dict[str, Any]) -> list[PolicyCitation]:
    source = criterion.get("source")
    if isinstance(source, dict):
        try:
            return [PolicyCitation.model_validate(source)]
        except ValidationError:
            return []
    return []


def _evaluate_numeric(value: float | None, operator: str, threshold: float | None) -> str:
    if value is None:
        return "MISSING"
    if threshold is None:
        return "NOT ASSESSED"
    if operator in (">=", "gte", "at_least"):
        return "SATISFIED" if value >= threshold else "NOT MET"
    if operator in ("<=", "lte", "at_most"):
        return "SATISFIED" if value <= threshold else "NOT MET"
    if operator in ("==", "=", "eq"):
        return "SATISFIED" if value == threshold else "NOT MET"
    if operator in (">", "gt"):
        return "SATISFIED" if value > threshold else "NOT MET"
    if operator in ("<", "lt"):
        return "SATISFIED" if value < threshold else "NOT MET"
    return "NOT ASSESSED"


def evaluate_loan(request: LoanEligibilityRequest) -> LoanEligibilityResponse:
    context = _rag_context(request.rag_answer, request.rag_context)
    criteria: list = []
    missing: list[str] = []

    known_fields = {
        "monthly_income": ("Monthly income", request.monthly_income),
        "employment_type": ("Employment type", request.employment_type),
        "existing_obligations": ("Existing financial obligations", request.existing_obligations),
        "requested_loan_amount": ("Requested loan amount", request.requested_loan_amount),
        "loan_tenure_months": ("Loan tenure", request.loan_tenure_months),
    }
    for field, (name, value) in known_fields.items():
        if value is None:
            missing.append(field)

    if context.policy_criteria:
        for criterion in context.policy_criteria:
            if "document" in str(criterion.get("field") or criterion.get("name") or "").lower():
                continue
            name = str(criterion.get("name") or criterion.get("field") or "Policy criterion")
            field = str(criterion.get("field") or "").strip().lower()
            supplied = known_fields.get(field, (name, None))[1] if field else None
            threshold = criterion.get("value")
            try:
                threshold_value = float(threshold) if threshold is not None and isinstance(threshold, (int, float, str)) else None
            except (TypeError, ValueError):
                threshold_value = None
            if supplied is None:
                status = "MISSING"
            elif isinstance(criterion.get("allowed_values"), list):
                allowed = {str(value).strip().lower() for value in criterion["allowed_values"]}
                status = "SATISFIED" if str(supplied).strip().lower() in allowed else "NOT MET"
            elif threshold_value is None and threshold is not None and not isinstance(supplied, (int, float)):
                operator = str(criterion.get("operator", "=="))
                expected = str(threshold).strip().lower()
                actual = str(supplied).strip().lower()
                if operator in {"!=", "not_in"}:
                    status = "SATISFIED" if actual != expected else "NOT MET"
                elif operator in {"==", "=", "in"}:
                    status = "SATISFIED" if actual == expected else "NOT MET"
                else:
                    status = "NOT ASSESSED"
            elif threshold_value is None:
                status = "NOT ASSESSED"
            elif isinstance(supplied, (int, float)):
                status = _evaluate_numeric(float(supplied), str(criterion.get("operator", ">=")), threshold_value)
            explanation = str(
                criterion.get("explanation")
                or f"Status is based on the supplied customer value and documented criterion."
            )
            criteria.append({
                "name": name,
                "status": status,
                "explanation": explanation,
                "supplied_value": supplied,
                "required_value": threshold if threshold is not None else criterion.get("allowed_values"),
                "citations": _criterion_source(criterion),
            })
    else:
        for field, (name, value) in known_fields.items():
            criteria.append({
                "name": name,
                "status": "MISSING" if value is None else "NOT ASSESSED",
                "explanation": (
                    "The customer value is missing."
                    if value is None
                    else "No authoritative numeric or policy threshold was supplied, so this condition cannot be assessed."
                ),
                "supplied_value": value,
                "required_value": None,
                "citations": [],
            })

    if context.policy_criteria:
        # Missing criteria fields not represented in the RAG list should still be explicitly identified.
        represented = {
            str(c.get("field")).lower()
            for c in context.policy_criteria
            if c.get("field")
        }
        for field, (name, value) in known_fields.items():
            if field not in represented and value is None:
                continue

    suggested_documents: list[str] = []
    for criterion in context.policy_criteria:
        if criterion.get("document"):
            suggested_documents.append(str(criterion["document"]))
        if "document" in str(criterion.get("name") or criterion.get("field") or "").lower():
            if criterion.get("name"):
                suggested_documents.append(str(criterion["name"]))

    limitations = list(context.limitations)
    if not context.citations:
        limitations.append("Reliable policy citations are unavailable; no loan approval or rejection is determined.")

    return LoanEligibilityResponse(
        criteria=[EligibilityCriterion.model_validate(c) for c in criteria],
        missing_information=sorted(set(missing)),
        suggested_documents=list(dict.fromkeys(suggested_documents)),
        citations=context.citations,
        limitations=list(dict.fromkeys(limitations)),
    )


def calculate_emi(principal: float, annual_rate: float, tenure_months: int) -> float:
    monthly_rate = annual_rate / 100.0 / 12.0
    if monthly_rate == 0:
        return round(principal / tenure_months, 2)
    factor = (1 + monthly_rate) ** tenure_months
    return round(principal * monthly_rate * factor / (factor - 1), 2)


def simulate_loan(request: LoanSimulationRequest) -> LoanSimulationResponse:
    baseline = evaluate_loan(request.baseline)
    modified = evaluate_loan(request.modified)
    changed: list[str] = []
    fields = (
        ("monthly_income", "Monthly income"),
        ("existing_obligations", "Existing financial obligations"),
        ("requested_loan_amount", "Requested loan amount"),
        ("loan_tenure_months", "Loan tenure"),
    )
    for field, label in fields:
        before = getattr(request.baseline, field)
        after = getattr(request.modified, field)
        if before != after:
            changed.append(f"{label}: {before if before is not None else 'missing'} -> {after if after is not None else 'missing'}")

    baseline_criteria = {item.name: item for item in baseline.criteria}
    for modified_criterion in modified.criteria:
        original = baseline_criteria.get(modified_criterion.name)
        if original and original.status != modified_criterion.status:
            changed.append(
                f"{modified_criterion.name}: {original.status} -> {modified_criterion.status}"
            )

    baseline_emi = None
    modified_emi = None
    emi_disclaimer = "Indicative EMI is unavailable because no policy-cited interest rate was supplied."
    emi_source = None
    if request.annual_interest_rate is not None and request.annual_interest_rate_source is not None:
        if request.baseline.requested_loan_amount is not None and request.baseline.loan_tenure_months:
            baseline_emi = calculate_emi(
                request.baseline.requested_loan_amount,
                request.annual_interest_rate,
                request.baseline.loan_tenure_months,
            )
        if request.modified.requested_loan_amount is not None and request.modified.loan_tenure_months:
            modified_emi = calculate_emi(
                request.modified.requested_loan_amount,
                request.annual_interest_rate,
                request.modified.loan_tenure_months,
            )
        emi_source = request.annual_interest_rate_source
        emi_disclaimer = (
            "Illustrative EMI uses the annual rate and citation supplied by the RAG/policy source; "
            "verify the policy remains current."
        )

    return LoanSimulationResponse(
        baseline=baseline,
        modified=modified,
        conditions_changed=changed,
        indicative_emi=baseline_emi,
        modified_indicative_emi=modified_emi,
        emi_source=emi_source,
        emi_disclaimer=emi_disclaimer,
    )
