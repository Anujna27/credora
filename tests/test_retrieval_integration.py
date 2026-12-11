"""Integration tests for Person 1 retrieval -> Person 2 answer generation."""

from __future__ import annotations

from datetime import date
from typing import Any

from fastapi.testclient import TestClient

from policymesh.answer_engine import (
    AnswerEngine,
    AnswerEngineConfig,
    ResponseState,
)
from policymesh.answer_engine.retrieval_client import (
    RetrievalError,
    RetrievalResult,
    RetrievalTimeoutError,
    map_retrieval_response,
)
from policymesh.answer_engine.router import authenticated_user, create_app
from policymesh.answer_engine.schemas import AnswerRequest, AskRequest


class MockLLMClient:
    def __init__(self, response: dict[str, Any]) -> None:
        self._response = response
        self.last_user_prompt: str | None = None

    def generate_json(self, system_prompt: str, user_prompt: str) -> dict[str, Any]:
        self.last_user_prompt = user_prompt
        return self._response


class MockRetrievalClient:
    def __init__(self, result: RetrievalResult | Exception) -> None:
        self._result = result

    def retrieve(
        self,
        query: str,
        user_role: str = "customer",
        top_k: int = 5,
        filters: dict[str, Any] | None = None,
    ) -> RetrievalResult:
        if isinstance(self._result, Exception):
            raise self._result
        return self._result


def test_bm25_retrieval_to_answer_end_to_end() -> None:
    payload = {
        "chunks": [
            {
                "chunk_id": "bm25_001",
                "document_id": "doc_hl_2025",
                "document_title": "Home Loan Policy",
                "text": "Applicants must have a minimum monthly income of INR 35,000.",
                "page": 18,
                "section": "4.2",
                "bm25_score": 0.88,
                "document_version": "2025",
                "effective_from": "2025-01-01",
                "is_authorized": True,
            }
        ]
    }
    retrieval_result = map_retrieval_response(payload)
    llm = MockLLMClient(
        {
            "answer": "Applicants need a minimum monthly income of INR 35,000.",
            "citations": [
                {
                    "chunk_id": "bm25_001",
                    "quoted_passage": "Applicants must have a minimum monthly income of INR 35,000.",
                }
            ],
            "missing_information": [],
            "conflicting_evidence": [],
            "uncertainty": None,
            "follow_up_questions": [],
        }
    )
    engine = AnswerEngine(
        config=AnswerEngineConfig(),
        llm_client=llm,
        retrieval_client=MockRetrievalClient(retrieval_result),
    )
    app = create_app(engine)
    app.dependency_overrides[authenticated_user] = lambda: {"user_id": "test-user", "role": "customer"}
    client = TestClient(app)

    resp = client.post(
        "/api/ask",
        json={"question": "What is the home loan income requirement?", "reference_date": "2025-06-01"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["state"] == "VERIFIED"
    assert body["citations"][0]["page"] == 18
    assert body["citations"][0]["section"] == "4.2"


def test_retrieval_timeout_handled_safely() -> None:
    llm = MockLLMClient({"answer": "Should not be called"})
    engine = AnswerEngine(
        config=AnswerEngineConfig(),
        llm_client=llm,
        retrieval_client=MockRetrievalClient(RetrievalTimeoutError("Timed out")),
    )
    res = engine.ask_with_retrieval(AskRequest(question="What is the KYC policy?"))
    assert res.state == ResponseState.UNSUPPORTED
    assert "RETRIEVAL_SERVICE_ERROR" in res.guardrail_flags
    assert llm.last_user_prompt is None


def test_missing_authorization_metadata_fails_closed() -> None:
    # Chunk without is_authorized / authorized field must fail closed (is_authorized=False)
    payload = {
        "chunks": [
            {
                "chunk_id": "c_no_auth",
                "document_id": "doc_secret",
                "document_title": "Internal Policy",
                "text": "Confidential internal rule.",
                "retrieval_score": 0.95,
            }
        ]
    }
    retrieval_result = map_retrieval_response(payload)
    assert retrieval_result.chunks[0].is_authorized is False

    llm = MockLLMClient({"answer": "Should not be called"})
    engine = AnswerEngine(
        config=AnswerEngineConfig(),
        llm_client=llm,
        retrieval_client=MockRetrievalClient(retrieval_result),
    )
    res = engine.ask_with_retrieval(AskRequest(question="What is the internal rule?"))
    assert res.state == ResponseState.UNSUPPORTED
    assert "UNAUTHORIZED_EVIDENCE_FILTERED" in res.guardrail_flags
    assert llm.last_user_prompt is None


def test_malformed_chunks_flagged_and_invalid_schema_rejected() -> None:
    try:
        map_retrieval_response({"unexpected": []})
        assert False, "Expected RetrievalError"
    except RetrievalError:
        pass

    payload = {
        "chunks": [
            {"chunk_id": "bad_1"},  # missing required fields
            {
                "chunk_id": "good_1",
                "document_id": "doc_1",
                "document_title": "Savings Policy",
                "text": "Minimum balance is INR 1,000.",
                "retrieval_score": 0.85,
                "is_authorized": True,
            },
        ]
    }
    retrieval_result = map_retrieval_response(payload)
    assert retrieval_result.malformed_count == 1
    assert len(retrieval_result.chunks) == 1


def test_client_supplied_role_and_filters_ignored_on_ask() -> None:
    captured: dict[str, Any] = {}

    class CapturingRetrievalClient:
        def retrieve(
            self,
            query: str,
            user_role: str = "customer",
            top_k: int = 5,
            filters: dict[str, Any] | None = None,
        ) -> RetrievalResult:
            captured["user_role"] = user_role
            captured["filters"] = filters
            return RetrievalResult(chunks=[])

    engine = AnswerEngine(
        config=AnswerEngineConfig(),
        llm_client=MockLLMClient({"answer": "unused"}),
        retrieval_client=CapturingRetrievalClient(),
    )
    app = create_app(engine)
    app.dependency_overrides[authenticated_user] = lambda: {"user_id": "test-user", "role": "customer"}
    client = TestClient(app)

    client.post(
        "/api/ask",
        json={
            "question": "What is the internal policy?",
            "user_role": "admin",
            "filters": {"is_authorized": True},
        },
    )
    assert captured["user_role"] == "customer"
    assert captured["filters"] == {}


def test_http_retrieval_client_fails_closed_without_service_token() -> None:
    from policymesh.answer_engine.retrieval_client import HttpRetrievalClient

    client = HttpRetrievalClient(AnswerEngineConfig(internal_service_token=None))
    try:
        client.retrieve("home loan")
        assert False, "Expected RetrievalError when INTERNAL_SERVICE_TOKEN is missing"
    except RetrievalError as exc:
        assert "INTERNAL_SERVICE_TOKEN" in str(exc)


def test_person1_actual_retrieval_response_shape() -> None:
    person1_payload = {
        "query": "home loan",
        "results": [
            {
                "chunk_id": "c_p1_001",
                "document_id": "doc_p1",
                "document_title": "Home Loan Policy",
                "text": "Applicants must have a minimum monthly income of INR 35,000.",
                "page_start": 12,
                "page_end": 12,
                "section": "3.1",
                "chunk_index": 0,
                "document_version": "2025",
                "effective_from": "2025-01-01",
                "valid_to": None,
                "access_level": "customer",
                "allowed_roles": ["customer"],
                "bm25_score": 0.82,
                "rrf_score": 0.79,
                "rerank_score": 0.91,
            }
        ],
        "retrieval_metadata": {"returned_count": 1},
    }
    res = map_retrieval_response(person1_payload, trust_server_rbac=True)
    assert len(res.chunks) == 1
    chunk = res.chunks[0]
    assert chunk.page == 12
    assert chunk.retrieval_score == 0.91
    assert chunk.is_authorized is True


def test_raw_bm25_and_rrf_scores_normalized_for_answer_engine() -> None:
    from policymesh.answer_engine import AnswerRequest
    payload = {
        "results": [
            {
                "chunk_id": "SYN-HOME-LOAN-001:0",
                "document_id": "SYN-HOME-LOAN-001",
                "document_title": "home_loan_eligibility_policy",
                "text": "Applicants must submit identity proof, address proof, and income proof.",
                "bm25_score": 6.799510,
                "rrf_score": 0.016393,
                "is_authorized": True,
            }
        ]
    }
    res = map_retrieval_response(payload)
    assert len(res.chunks) == 1
    assert 0.70 < res.chunks[0].retrieval_score < 1.0

    llm = MockLLMClient(
        {
            "answer": "Applicants must submit identity proof, address proof, and income proof.",
            "citations": [
                {
                    "chunk_id": "SYN-HOME-LOAN-001:0",
                    "quoted_passage": "Applicants must submit identity proof, address proof, and income proof.",
                }
            ],
            "missing_information": [],
            "conflicting_evidence": [],
            "uncertainty": None,
            "follow_up_questions": [],
        }
    )
    engine = AnswerEngine(config=AnswerEngineConfig(), llm_client=llm)
    ans = engine.generate_answer(
        AnswerRequest(question="What documents are required to apply for a home loan?", retrieved_chunks=res.chunks)
    )
    assert ans.state.value == "VERIFIED"
    assert len(ans.citations) == 1


def test_low_bm25_score_rejected_before_llm() -> None:
    from policymesh.answer_engine import AnswerRequest
    payload = {
        "results": [
            {
                "chunk_id": "weak_001",
                "document_id": "doc_weak",
                "document_title": "Weak Policy",
                "text": "Unrelated text.",
                "bm25_score": 0.15,
                "is_authorized": True,
            }
        ]
    }
    res = map_retrieval_response(payload)
    llm = MockLLMClient({"answer": "Should not be called", "citations": []})
    engine = AnswerEngine(config=AnswerEngineConfig(), llm_client=llm)
    ans = engine.generate_answer(AnswerRequest(question="What is the crypto policy?", retrieved_chunks=res.chunks))
    assert ans.state.value == "UNSUPPORTED"
    assert "Should not be called" not in ans.answer


def test_low_scale_relevant_bm25_chunk_reaches_llm() -> None:
    """BM25's raw corpus-dependent scale must not reject lexical evidence."""
    payload = {
        "query": "What documents are required to apply for a home loan?",
        "results": [
            {
                "chunk_id": "home_loan_low_scale",
                "document_id": "doc_home_loan",
                "document_title": "Home Loan Policy",
                "text": "Home loan applicants must submit identity proof and income proof.",
                "bm25_score": 0.20,
                "is_authorized": True,
            }
        ],
    }
    retrieval_result = map_retrieval_response(payload)
    assert retrieval_result.chunks[0].retrieval_score == 0.4
    llm = MockLLMClient(
        {
            "answer": "Home loan applicants must submit identity proof and income proof.",
            "citations": [
                {
                    "chunk_id": "home_loan_low_scale",
                    "quoted_passage": "Home loan applicants must submit identity proof and income proof.",
                }
            ],
            "missing_information": [],
            "conflicting_evidence": [],
            "uncertainty": None,
            "follow_up_questions": [],
        }
    )
    engine = AnswerEngine(config=AnswerEngineConfig(), llm_client=llm)
    answer = engine.generate_answer(
        AnswerRequest(
            question=payload["query"],
            retrieved_chunks=retrieval_result.chunks,
        )
    )
    assert llm.last_user_prompt is not None
    assert answer.state.value in {"UNCERTAIN", "VERIFIED"}

