import pytest

from app.policymesh import calculate_emi, simulate_loan
from app.reasoning.conformal import ConformalCalibrator
from app.reasoning.z3_verifier import Z3PolicyVerifier
from app.schemas import (
    CalibrationSample,
    LoanEligibilityRequest,
    LoanSimulationRequest,
    PolicyCitation,
    PolicyRuleIngestItem,
    RuleCondition,
    RuleEffect,
    UserContext,
)


def make_rule(rule_id="r1", *, conditions=None, outcome=True, exceptions=None, **kwargs):
    return PolicyRuleIngestItem(
        rule_id=rule_id,
        document_id="doc-1",
        document_title="Policy",
        title=rule_id,
        description="test rule",
        conditions=conditions or [],
        exceptions=exceptions or [],
        effect=RuleEffect(outcome_field="eligible", outcome_value=outcome),
        **kwargs,
    )


USER = UserContext(user_id="u1", role="student", department="loans", scheme="2024")


def verify(rules, facts, **kwargs):
    return Z3PolicyVerifier().verify(rules, USER, facts, **kwargs)


def test_z3_matching_failed_missing_and_empty_rules():
    condition = [RuleCondition(field="income", operator=">=", value=50000)]
    assert verify([make_rule(conditions=condition)], {"income": 60000}).z3_status == "SAT"
    failed = verify([make_rule(conditions=condition)], {"income": 40000})
    assert failed.z3_status == "UNSAT"
    missing = verify([make_rule(conditions=condition)], {})
    assert missing.z3_status == "INCOMPLETE"
    assert verify([], {}).z3_status == "NO_RULES"


def test_z3_same_outcome_conflict_and_exception_paths():
    condition = [RuleCondition(field="x", operator="==", value=1)]
    same = verify([make_rule("a", conditions=condition), make_rule("b", conditions=condition)], {"x": 1})
    assert same.z3_status == "SAT"
    conflict = verify([make_rule("a", conditions=condition, outcome=True), make_rule("b", conditions=condition, outcome=False)], {"x": 1})
    assert conflict.z3_status == "CONFLICT"
    exempted = verify([make_rule(conditions=condition, exceptions=[RuleCondition(field="waiver", operator="==", value=True)])], {"x": 1, "waiver": True})
    assert exempted.rule_traces[0].status == "EXEMPTED"
    applies = verify([make_rule(conditions=condition, exceptions=[RuleCondition(field="waiver", operator="==", value=True)])], {"x": 1, "waiver": False})
    assert applies.rule_traces[0].status == "PASSED"


def test_z3_filters_superseded_temporal_scheme_department_and_rbac():
    old = make_rule("old", outcome=True)
    new = make_rule("new", outcome=False, supersedes_rule_id="old", effective_from="2025-01-01", applicable_schemes=["2024"], applicable_departments=["loans"])
    result = verify([old, new], {}, scheme="2024", department="loans", reference_date="2026-01-01")
    assert [t.rule_id for t in result.rule_traces] == ["new"]
    future = verify([new], {}, scheme="2024", department="loans", reference_date="2024-01-01")
    assert future.z3_status == "NO_RULES"
    unauthorized = verify([make_rule(allowed_roles=["admin"])], {})
    assert unauthorized.z3_status == "NO_RULES"


def test_pending_rules_are_admin_opt_in_only():
    pending = make_rule(approval_status="pending")
    assert verify([pending], {}).z3_status == "NO_RULES"
    admin = UserContext(user_id="a1", role="admin")
    result = Z3PolicyVerifier().verify([pending], admin, {}, include_pending=True)
    assert result.z3_status == "SAT"


def test_conformal_fit_predict_and_small_sample_behavior():
    samples = [CalibrationSample(nonconformity_score=s, is_correct=True) for s in (0.05, 0.1, 0.2, 0.3, 0.4)]
    calibrator = ConformalCalibrator()
    result = calibrator.fit(0.2, samples)
    assert result.is_calibrated and result.calibration_size == 5
    assert result.q_hat == 0.4
    assert result.empirical_coverage == 1.0
    assert calibrator.predict(result.q_hat, result.q_hat, result.calibration_size)[1]
    assert calibrator.predict(0.9, result.q_hat, result.calibration_size)[0] == ["UNCERTAIN", "UNSUPPORTED"]
    with pytest.raises(ValueError):
        calibrator.fit_scores(samples[:4])
    assert calibrator.predict(0.1, result.q_hat, 4)[1] is False


def test_loan_emi_requires_rate_and_citation_and_preserves_source():
    base = LoanEligibilityRequest(requested_loan_amount=100000, loan_tenure_months=12)
    request = LoanSimulationRequest(
        baseline=base,
        modified=base,
        annual_interest_rate=12,
        annual_interest_rate_source=PolicyCitation(title="Policy", page_number=3, section="Rates", source_uri="https://example.test"),
    )
    result = simulate_loan(request)
    assert result.indicative_emi == calculate_emi(100000, 12, 12)
    assert result.modified_indicative_emi == result.indicative_emi
    assert result.emi_source.title == "Policy"
    no_source = simulate_loan(LoanSimulationRequest(baseline=base, modified=base, annual_interest_rate=12))
    assert no_source.indicative_emi is None and no_source.modified_indicative_emi is None
