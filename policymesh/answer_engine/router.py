"""FastAPI router for Person 2's internal answer endpoint."""

from __future__ import annotations

from fastapi import APIRouter, FastAPI

from .engine import AnswerEngine
from .schemas import AnswerRequest, AnswerResponse, AskRequest


def create_answer_router(engine: AnswerEngine | None = None) -> APIRouter:
    """Create the FastAPI router exposing /internal/answer and /api/ask."""
    router = APIRouter(tags=["answer-engine"])
    active_engine = engine or AnswerEngine()

    @router.post("/internal/answer", response_model=AnswerResponse)
    def internal_answer(request: AnswerRequest) -> AnswerResponse:
        """Internal-only endpoint called by the trusted backend after retrieval & authz.

        Authorization MUST be enforced by the trusted backend before calling this endpoint.
        """
        return active_engine.generate_answer(request, caller_is_trusted=True)

    @router.post("/api/ask", response_model=AnswerResponse)
    def ask_question(request: AskRequest) -> AnswerResponse:
        """Orchestrated endpoint: calls Person 1's /internal/retrieve then AnswerEngine."""
        return active_engine.ask_with_retrieval(request, verified_user_role="customer")

    return router


def create_app(engine: AnswerEngine | None = None) -> FastAPI:
    """Standalone FastAPI app factory for testing or microservice deployment."""
    app = FastAPI(title="PolicyMesh Answer Generation & Trust Engine")
    app.include_router(create_answer_router(engine))
    return app
