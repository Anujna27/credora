from fastapi.testclient import TestClient
import pytest

from policymesh.answer_engine.config import AnswerEngineConfig
from policymesh.answer_engine.engine import AnswerEngine
from policymesh.answer_engine.router import create_app
import policymesh.answer_engine.firebase_auth as firebase_auth


def test_api_ask_rejects_missing_firebase_token() -> None:
    app = create_app(AnswerEngine(config=AnswerEngineConfig()))
    response = TestClient(app).post("/api/ask", json={"question": "What is the policy?"})
    assert response.status_code == 401


def test_api_ask_fails_closed_when_firebase_is_unconfigured() -> None:
    app = create_app(AnswerEngine(config=AnswerEngineConfig(firebase_credentials_path="")))
    response = TestClient(app).post(
        "/api/ask",
        headers={"Authorization": "Bearer not-a-real-token"},
        json={"question": "What is the policy?"},
    )
    assert response.status_code == 503


def test_api_ask_rejects_malformed_bearer_header() -> None:
    app = create_app(AnswerEngine(config=AnswerEngineConfig()))
    response = TestClient(app).post(
        "/api/ask", headers={"Authorization": "Token abc"}, json={"question": "What is the policy?"}
    )
    assert response.status_code == 401


def test_malformed_custom_claims_fail_closed(monkeypatch) -> None:
    class FakeAuth:
        @staticmethod
        def verify_id_token(token):
            return {"uid": "u1", "aud": "project", "custom_claims": "not-a-map"}

    monkeypatch.setattr(firebase_auth, "_firebase_auth", FakeAuth())
    monkeypatch.setattr(firebase_auth, "_firebase_init_error", False)
    with pytest.raises(Exception) as exc:
        firebase_auth.require_firebase_user("Bearer token", "firebase_or_jwt", "configured.json", "project")
    assert getattr(exc.value, "status_code", None) == 403
