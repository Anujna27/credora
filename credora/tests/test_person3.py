from fastapi.testclient import TestClient

from app.auth.rbac import create_access_token
from app.config import get_settings
from app.main import app
from app.reasoning.z3_verifier import Z3PolicyVerifier
from app.schemas import PolicyRuleIngestItem, RuleCondition, RuleEffect, UserContext


def customer_headers():
    token = create_access_token("student-1", "student", settings=get_settings())
    return {"Authorization": f"Bearer {token}"}


def test_verifier_passes_matching_rule():
    rule = PolicyRuleIngestItem(
        rule_id="attendance",
        document_id="doc-1",
        document_title="Attendance Rules",
        title="Minimum attendance",
        description="Student must meet attendance.",
        conditions=[RuleCondition(field="attendance", operator=">=", value=75)],
        effect=RuleEffect(outcome_field="eligible", outcome_value=True),
    )
    result = Z3PolicyVerifier().verify(
        [rule],
        UserContext(user_id="s1", role="student"),
        {"attendance": 80},
    )
    assert result.verification_status == "VERIFIED"
    assert result.z3_status == "SAT"


def test_verifier_reports_missing_fact():
    rule = PolicyRuleIngestItem(
        rule_id="credits",
        document_id="doc-1",
        document_title="Credit Rules",
        title="Credit requirement",
        description="Student must have enough credits.",
        conditions=[RuleCondition(field="credits", operator=">=", value=120)],
        effect=RuleEffect(outcome_field="eligible", outcome_value=True),
    )
    result = Z3PolicyVerifier().verify(
        [rule],
        UserContext(user_id="s1", role="student"),
        {},
    )
    assert result.verification_status == "UNCERTAIN"
    assert "credits" in result.missing_facts


def test_health_and_dev_token():
    settings = get_settings()
    client = TestClient(app)
    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"

    token = create_access_token("student-1", "student", settings=settings)
    assert isinstance(token, str) and token


def test_upi_action_and_draft_are_safe():
    client = TestClient(app)
    suggestion = client.post(
        "/api/decision-support/actions/suggest",
        json={
            "query": "My money was deducted but the receiver has not received it.",
            "rag_answer": "The dispute procedure requires submitting the transaction details.",
            "rag_context": {
                "answer": "The dispute procedure requires submitting the transaction details.",
                "citations": [],
                "policy_criteria": [],
                "retrieved": True,
            },
        },
        headers=customer_headers(),
    )
    assert suggestion.status_code == 200
    assert any(item["draft_type"] == "upi_complaint" for item in suggestion.json()["suggestions"])

    draft = client.post(
        "/api/decision-support/actions/draft",
        json={
            "draft_type": "upi_complaint",
            "details": {
                "transaction_date": "2026-12-10",
                "transaction_reference": "UPI123",
                "amount": 1250.50,
            },
        },
        headers=customer_headers(),
    )
    assert draft.status_code == 200
    body = draft.json()
    assert "UPI123" in body["draft"]
    assert body["missing_fields"] == []
    assert body["ready_to_finalize"] is True
    assert body["review_required"] is True
    assert body["confirmed"] is False


def test_draft_requires_missing_upi_details():
    client = TestClient(app)
    draft = client.post(
        "/api/decision-support/actions/draft",
        json={
            "draft_type": "upi_complaint",
            "details": {"bank_name": "Example Bank"},
        },
        headers=customer_headers(),
    )
    assert draft.status_code == 200
    assert set(draft.json()["missing_fields"]) == {
        "transaction_date",
        "transaction_reference",
        "amount",
    }
    assert draft.json()["ready_to_finalize"] is False


def test_checklist_marks_fallback_items_not_assessed():
    client = TestClient(app)
    response = client.post(
        "/api/decision-support/loan/checklist",
        json={
            "checklist_type": "loan_application",
            "customer_request": "What documents do I need?",
        },
        headers=customer_headers(),
    )
    assert response.status_code == 200
    body = response.json()
    assert body["items"]
    assert all(item["requirement"] == "not_assessed" for item in body["items"])
    assert body["limitations"]


def test_documented_loan_criteria_are_evaluated():
    client = TestClient(app)
    response = client.post(
        "/api/decision-support/loan/eligibility",
        json={
            "monthly_income": 60000,
            "employment_type": "salaried",
            "existing_obligations": 5000,
            "requested_loan_amount": 500000,
            "loan_tenure_months": 36,
            "rag_context": {
                "answer": "Documented criteria",
                "retrieved": True,
                "citations": [
                    {
                        "title": "Loan Policy",
                        "page_number": 4,
                        "section": "Eligibility",
                        "snippet": "Minimum monthly income is 50000.",
                    }
                ],
                "policy_criteria": [
                    {
                        "name": "Minimum monthly income",
                        "field": "monthly_income",
                        "operator": ">=",
                        "value": 50000,
                        "explanation": "The supplied policy sets a minimum monthly income.",
                        "source": {
                            "title": "Loan Policy",
                            "page_number": 4,
                            "section": "Eligibility",
                        },
                    }
                ],
            },
        },
        headers=customer_headers(),
    )
    assert response.status_code == 200
    criterion = response.json()["criteria"][0]
    assert criterion["status"] == "SATISFIED"


def test_loan_simulation_updates_emi_and_conditions():
    client = TestClient(app)
    response = client.post(
        "/api/decision-support/loan/simulate",
        json={
            "baseline": {
                "monthly_income": 50000,
                "existing_obligations": 5000,
                "requested_loan_amount": 300000,
                "loan_tenure_months": 36,
            },
            "modified": {
                "monthly_income": 70000,
                "existing_obligations": 3000,
                "requested_loan_amount": 200000,
                "loan_tenure_months": 24,
            },
            "annual_interest_rate": 10,
            "annual_interest_rate_source": {
                "title": "Official loan policy",
                "page_number": 12,
                "section": "Interest rate",
                "source_uri": "https://bank.example/policy",
            },
        },
        headers=customer_headers(),
    )
    assert response.status_code == 200
    body = response.json()
    assert body["is_hypothetical"] is True
    assert body["indicative_emi"] is not None
    assert body["modified_indicative_emi"] is not None
    assert body["emi_source"]["title"] == "Official loan policy"
    assert len(body["conditions_changed"]) >= 3


def test_loan_simulation_does_not_calculate_emi_without_citation():
    from app.policymesh import simulate_loan
    from app.schemas import LoanEligibilityRequest, LoanSimulationRequest

    simulation = simulate_loan(LoanSimulationRequest(
        baseline=LoanEligibilityRequest(requested_loan_amount=100000, loan_tenure_months=12),
        modified=LoanEligibilityRequest(requested_loan_amount=100000, loan_tenure_months=12),
        annual_interest_rate=10,
    ))
    assert simulation.indicative_emi is None
    assert simulation.modified_indicative_emi is None


def test_static_dashboard_is_served():
    client = TestClient(app)
    response = client.get("/")
    assert response.status_code == 200
    assert "PolicyMesh" in response.text


def test_person2_answer_response_is_accepted_and_citations_preserved():
    client = TestClient(app)
    rag_response = {
        "answer": "Follow the documented UPI dispute procedure.",
        "state": "VERIFIED",
        "evidence_status": "SUFFICIENT",
        "confidence_label": "HIGH",
        "citations": [
            {
                "document_id": "upi-policy",
                "document_title": "Failed UPI Transaction Procedure",
                "page": 2,
                "section": "Customer steps",
                "chunk_id": "upi-chunk-1",
                "quoted_passage": "Contact support with the transaction reference.",
            }
        ],
        "suggested_actions": ["Raise a UPI transaction complaint"],
        "missing_information": [],
        "conflicting_evidence": [],
        "guardrail_flags": [],
    }
    response = client.post(
        "/api/decision-support/actions/suggest",
        json={
            "query": "How do I complain about a UPI transaction?",
            "rag_context": rag_response,
        },
        headers=customer_headers(),
    )
    assert response.status_code == 200
    result = response.json()
    assert result["citations"][0]["document_id"] == "upi-policy"
    assert result["citations"][0]["page_number"] == 2
    assert any("UPI" in item["title"] for item in result["suggestions"])


def test_internal_routes_require_team_service_token(monkeypatch):
    from app.config import get_settings

    monkeypatch.setenv("INTERNAL_SERVICE_TOKEN", "unit-test-service-token")
    get_settings.cache_clear()
    try:
        client = TestClient(app)
        body = {"query": "Failed UPI transfer"}
        unauthorized = client.post("/internal/actions/suggest", json=body)
        assert unauthorized.status_code == 401
        authorized = client.post(
            "/internal/actions/suggest",
            json=body,
            headers={"X-Service-Token": "unit-test-service-token"},
        )
        assert authorized.status_code == 200
    finally:
        get_settings.cache_clear()


def test_invalid_action_inputs_return_validation_error():
    client = TestClient(app)
    invalid_query = client.post(
        "/api/decision-support/actions/suggest",
        json={"query": "   "},
        headers=customer_headers(),
    )
    assert invalid_query.status_code == 422

    invalid_date = client.post(
        "/api/decision-support/actions/draft",
        json={
            "draft_type": "upi_complaint",
            "details": {
                "transaction_date": "not-a-date",
                "transaction_reference": "UPI123",
                "amount": 100,
            },
        },
        headers=customer_headers(),
    )
    assert invalid_date.status_code == 422
