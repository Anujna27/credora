"""Z3 formal policy verification and what-if simulation engine."""

from __future__ import annotations

from typing import Any

import z3

from app.auth.rbac import is_record_authorized
from app.models import PolicyRuleRecord
from app.retrieval.bm25 import is_temporally_valid
from app.schemas import (
    PolicyRuleIngestItem,
    RuleCondition,
    RuleEffect,
    RuleEvaluationTrace,
    SimulateResponse,
    UserContext,
    VerifyResponse,
)


def _fact_matches_condition(cond: RuleCondition, facts: dict[str, int | float | bool | str]) -> bool:
    if cond.field not in facts:
        return False
    actual = facts[cond.field]
    expected = cond.value
    if cond.operator == "==":
        return actual == expected
    if cond.operator == "!=":
        return actual != expected
    if cond.operator == "in":
        return actual in (expected if isinstance(expected, list) else [expected])
    if cond.operator == "not_in":
        return actual not in (expected if isinstance(expected, list) else [expected])
    if cond.operator in {">=", "<=", ">", "<"}:
        try:
            if cond.operator == ">=":
                return float(actual) >= float(expected)
            if cond.operator == "<=":
                return float(actual) <= float(expected)
            if cond.operator == ">":
                return float(actual) > float(expected)
            return float(actual) < float(expected)
        except (TypeError, ValueError):
            return False
    return False


def _infer_var_types(
    rules: list[PolicyRuleIngestItem],
    facts: dict[str, int | float | bool | str],
) -> dict[str, str]:
    types: dict[str, str] = {}

    def _register(name: str, val: Any) -> None:
        if isinstance(val, bool):
            if name not in types:
                types[name] = "bool"
        elif isinstance(val, float):
            types[name] = "real"
        elif isinstance(val, int):
            if name not in types:
                types[name] = "int"
        elif isinstance(val, str):
            if name not in types:
                types[name] = "str"
        elif isinstance(val, list):
            for item in val:
                _register(name, item)

    for k, v in facts.items():
        _register(k, v)
    for rule in rules:
        for cond in rule.conditions + rule.exceptions:
            _register(cond.field, cond.value)
        _register(rule.effect.outcome_field, rule.effect.outcome_value)
    return types


def _make_z3_vars(var_types: dict[str, str]) -> dict[str, Any]:
    z3_vars: dict[str, Any] = {}
    for name, vtype in var_types.items():
        if vtype == "bool":
            z3_vars[name] = z3.Bool(name)
        elif vtype == "real":
            z3_vars[name] = z3.Real(name)
        elif vtype == "int":
            z3_vars[name] = z3.Int(name)
        else:
            z3_vars[name] = z3.String(name)
    return z3_vars


def _to_z3_literal(val: Any, vtype: str) -> Any:
    if vtype == "bool":
        return z3.BoolVal(bool(val))
    if vtype == "real":
        return z3.RealVal(str(val))
    if vtype == "int":
        return z3.IntVal(int(val))
    return z3.StringVal(str(val))


def _compile_condition(cond: RuleCondition, z3_vars: dict[str, Any], var_types: dict[str, str]) -> Any:
    var = z3_vars[cond.field]
    vtype = var_types[cond.field]
    op = cond.operator
    val = cond.value

    if op in ("in", "not_in"):
        items = val if isinstance(val, list) else [val]
        clauses = [var == _to_z3_literal(item, vtype) for item in items]
        expr = z3.Or(*clauses) if clauses else z3.BoolVal(False)
        return expr if op == "in" else z3.Not(expr)

    lit = _to_z3_literal(val, vtype)
    if op == "==":
        return var == lit
    if op == "!=":
        return var != lit
    if op == ">=":
        return var >= lit
    if op == "<=":
        return var <= lit
    if op == ">":
        return var > lit
    if op == "<":
        return var < lit
    raise ValueError(f"Unsupported operator: {op}")


def _format_cond(cond: RuleCondition) -> str:
    return f"{cond.field} {cond.operator} {cond.value}"


class Z3PolicyVerifier:
    """Formal neuro-symbolic policy verifier backed by Z3 SMT solver."""

    @staticmethod
    def record_to_schema(record: PolicyRuleRecord) -> PolicyRuleIngestItem:
        return PolicyRuleIngestItem(
            rule_id=record.rule_id,
            document_id=record.document_id,
            document_title=record.document_title,
            rule_type=record.rule_type,
            title=record.title,
            description=record.description,
            conditions=[RuleCondition(**c) for c in (record.conditions_json or [])],
            effect=RuleEffect(**(record.effect_json or {})),
            exceptions=[RuleCondition(**e) for e in (record.exceptions_json or [])],
            applicable_schemes=list(record.applicable_schemes or []),
            applicable_departments=list(record.applicable_departments or []),
            effective_from=record.effective_from,
            effective_to=record.effective_to,
            page_number=record.page_number,
            section=record.section,
            approval_status=record.approval_status,  # type: ignore[arg-type]
            allowed_roles=list(record.allowed_roles or []),  # type: ignore[arg-type]
            supersedes_rule_id=record.supersedes_rule_id,
        )

    def filter_applicable_rules(
        self,
        rules: list[PolicyRuleIngestItem],
        user: UserContext,
        scheme: str | None = None,
        department: str | None = None,
        reference_date: str | None = None,
        rule_ids: list[str] | None = None,
        superseded_ids: set[str] | None = None,
        include_pending: bool = False,
    ) -> list[PolicyRuleIngestItem]:
        allowed_statuses = {"approved", "pending"} if (include_pending and user.role == "admin") else {"approved"}
        requested_ids = set(rule_ids) if rule_ids else None

        candidates: list[PolicyRuleIngestItem] = []
        local_superseded: set[str] = set(superseded_ids or set())
        for rule in rules:
            if not is_record_authorized(user, rule.allowed_roles, rule.applicable_departments):
                continue
            if rule.approval_status not in allowed_statuses:
                continue
            if requested_ids is not None and rule.rule_id not in requested_ids:
                continue
            if scheme and rule.applicable_schemes:
                if scheme.lower() not in [s.lower() for s in rule.applicable_schemes]:
                    continue
            if department and rule.applicable_departments:
                if department.lower() not in [d.lower() for d in rule.applicable_departments]:
                    continue
            if not is_temporally_valid(rule.effective_from, rule.effective_to, reference_date):
                continue
            candidates.append(rule)
            if rule.supersedes_rule_id:
                local_superseded.add(rule.supersedes_rule_id)

        return [r for r in candidates if r.rule_id not in local_superseded]

    def verify(
        self,
        rules: list[PolicyRuleIngestItem],
        user: UserContext,
        facts: dict[str, int | float | bool | str],
        scheme: str | None = None,
        department: str | None = None,
        reference_date: str | None = None,
        rule_ids: list[str] | None = None,
        include_pending: bool = False,
    ) -> VerifyResponse:
        applicable = self.filter_applicable_rules(
            rules=rules,
            user=user,
            scheme=scheme,
            department=department,
            reference_date=reference_date,
            rule_ids=rule_ids,
            include_pending=include_pending,
        )
        if not applicable:
            return VerifyResponse(
                verification_status="UNSUPPORTED",
                z3_status="NO_RULES",
                overall_outcome={},
                rule_traces=[],
                conflicting_rule_ids=[],
                missing_facts=[],
                explanation="No authorized, approved, temporally applicable rules were found.",
            )

        var_types = _infer_var_types(applicable, facts)
        z3_vars = _make_z3_vars(var_types)

        # Facts are asserted once and every rule is checked against this same
        # model.  This is deliberately solver-backed: a Python comparison is
        # useful for trace text, but never determines the formal result.
        fact_solver = z3.Solver()
        for field, value in facts.items():
            if field in z3_vars:
                try:
                    fact_solver.add(z3_vars[field] == _to_z3_literal(value, var_types[field]))
                except (TypeError, ValueError, z3.Z3Exception):
                    # An ill-typed supplied fact cannot satisfy a typed rule.
                    fact_solver.add(z3.BoolVal(False))

        traces: list[RuleEvaluationTrace] = []
        overall: dict[str, Any] = {}
        missing_facts: list[str] = []
        conflicting: list[str] = []
        passed_rules: list[PolicyRuleIngestItem] = []

        for rule in applicable:
            evaluated: list[str] = []
            failed: list[str] = []
            missing: list[str] = []
            is_exempted = False

            for cond in rule.exceptions:
                if cond.field not in facts:
                    continue
                evaluated.append("exception: " + _format_cond(cond))
                if _fact_matches_condition(cond, facts):
                    is_exempted = True

            if is_exempted:
                traces.append(RuleEvaluationTrace(
                    rule_id=rule.rule_id,
                    title=rule.title,
                    document_id=rule.document_id,
                    document_title=rule.document_title,
                    page_number=rule.page_number,
                    section=rule.section,
                    status="EXEMPTED",
                    evaluated_conditions=evaluated,
                    failed_conditions=[],
                    missing_inputs=[],
                    effect_summary=rule.effect.summary,
                ))
                continue

            for cond in rule.conditions:
                evaluated.append(_format_cond(cond))
                if cond.field not in facts:
                    missing.append(cond.field)
                    missing_facts.append(cond.field)
                elif cond.field not in z3_vars:
                    missing.append(cond.field)
                    missing_facts.append(cond.field)

            if missing:
                status = "MISSING_INPUTS"
            else:
                rule_solver = z3.Solver()
                rule_solver.add(fact_solver.assertions())
                try:
                    condition_exprs = [
                        _compile_condition(cond, z3_vars, var_types)
                        for cond in rule.conditions
                    ]
                    rule_solver.add(*condition_exprs)
                    solver_result = rule_solver.check()
                except (KeyError, ValueError, TypeError, z3.Z3Exception):
                    solver_result = z3.unsat
                if solver_result == z3.sat:
                    status = "PASSED"
                else:
                    status = "FAILED"
                    failed = [
                        _format_cond(cond)
                        for cond in rule.conditions
                        if not _fact_matches_condition(cond, facts)
                    ]

            traces.append(RuleEvaluationTrace(
                rule_id=rule.rule_id,
                title=rule.title,
                document_id=rule.document_id,
                document_title=rule.document_title,
                page_number=rule.page_number,
                section=rule.section,
                status=status,
                evaluated_conditions=evaluated,
                failed_conditions=failed,
                missing_inputs=missing,
                effect_summary=rule.effect.summary,
            ))

            if status == "PASSED":
                passed_rules.append(rule)

        # Encode all applicable effects in a second solver.  Rules with the
        # same outcome agree; different values for one outcome field make this
        # model UNSAT and are reported as a policy conflict.
        outcome_solver = z3.Solver()
        outcome_types: dict[str, str] = {}
        # Infer one common sort per outcome field so contradictory effects are
        # represented by one shared Z3 variable.
        for rule in passed_rules:
            field = rule.effect.outcome_field
            value = rule.effect.outcome_value
            if isinstance(value, float):
                outcome_types[field] = "real"
            elif field not in outcome_types:
                outcome_types[field] = "bool" if isinstance(value, bool) else "int" if isinstance(value, int) else "str"
        outcome_vars: dict[str, Any] = {
            field: z3.Const(f"__outcome_{field}", {
                "bool": z3.BoolSort(), "int": z3.IntSort(),
                "real": z3.RealSort(), "str": z3.StringSort(),
            }[vtype])
            for field, vtype in outcome_types.items()
            
        }
        for rule in passed_rules:
            field = rule.effect.outcome_field
            value = rule.effect.outcome_value
            vtype = outcome_types[field]
            outcome_solver.add(outcome_vars[field] == _to_z3_literal(value, vtype))
            if field not in overall:
                overall[field] = value
            elif str(overall[field]).lower() != str(value).lower():
                conflicting.extend([rule.rule_id])

        if outcome_solver.check() == z3.unsat:
            for rule in passed_rules:
                field = rule.effect.outcome_field
                if any(
                    other.effect.outcome_field == field
                    and str(other.effect.outcome_value).lower() != str(rule.effect.outcome_value).lower()
                    for other in passed_rules
                ):
                    conflicting.append(rule.rule_id)

        conflicting = list(dict.fromkeys(conflicting))
        missing_facts = list(dict.fromkeys(missing_facts))

        passed_count = sum(t.status == "PASSED" for t in traces)
        missing_count = sum(t.status == "MISSING_INPUTS" for t in traces)
        if conflicting:
            verification_status: Any = "CONFLICT"
            z3_status = "CONFLICT"
        elif missing_count:
            verification_status = "UNCERTAIN"
            z3_status = "INCOMPLETE"
        elif passed_count:
            verification_status = "VERIFIED"
            z3_status = "SAT"
        else:
            verification_status = "UNSUPPORTED"
            z3_status = "UNSAT"

        if conflicting:
            explanation = "Applicable rules produce conflicting outcomes."
        elif missing_count:
            explanation = "One or more applicable rules require missing facts."
        elif passed_count:
            explanation = "All applicable, authorized rules with sufficient facts were evaluated consistently."
        else:
            explanation = "No applicable rule passed the supplied facts."

        return VerifyResponse(
            verification_status=verification_status,
            z3_status=z3_status,
            overall_outcome=overall,
            rule_traces=traces,
            conflicting_rule_ids=conflicting,
            missing_facts=missing_facts,
            explanation=explanation,
        )

    def simulate(
        self,
        baseline_facts: dict[str, int | float | bool | str],
        modified_facts: dict[str, int | float | bool | str],
        user: UserContext,
        rules: list[PolicyRuleIngestItem],
        baseline_scheme: str | None = None,
        modified_scheme: str | None = None,
        department: str | None = None,
        reference_date: str | None = None,
        rule_ids: list[str] | None = None,
    ) -> SimulateResponse:
        baseline = self.verify(
            rules=rules,
            user=user,
            facts=baseline_facts,
            scheme=baseline_scheme,
            department=department,
            reference_date=reference_date,
            rule_ids=rule_ids,
        )
        modified = self.verify(
            rules=rules,
            user=user,
            facts=modified_facts,
            scheme=modified_scheme,
            department=department,
            reference_date=reference_date,
            rule_ids=rule_ids,
        )
        differences: list[str] = []
        if baseline.overall_outcome != modified.overall_outcome:
            differences.append("overall outcome changed")
        if baseline.verification_status != modified.verification_status:
            differences.append(
                f"verification status changed from {baseline.verification_status} to {modified.verification_status}"
            )
        changed_facts = sorted(set(baseline_facts) | set(modified_facts))
        differences.extend(
            f"{key}: {baseline_facts.get(key)!r} -> {modified_facts.get(key)!r}"
            for key in changed_facts
            if baseline_facts.get(key) != modified_facts.get(key)
        )
        return SimulateResponse(
            baseline=baseline,
            modified=modified,
            outcome_changed=(
                baseline.overall_outcome != modified.overall_outcome
                or baseline.verification_status != modified.verification_status
            ),
            differences=differences,
        )
