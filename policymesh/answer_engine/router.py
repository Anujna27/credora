"""FastAPI router for Person 2's internal answer endpoint."""

from __future__ import annotations

from fastapi import APIRouter, Depends, FastAPI, Header, Request
from fastapi.middleware.cors import CORSMiddleware

from .engine import AnswerEngine
from .schemas import AnswerRequest, AnswerResponse, AskRequest
from .firebase_auth import require_firebase_user


def authenticated_user(request: Request, authorization: str | None = Header(default=None)) -> dict[str, str]:
    cfg = request.app.state.answer_config
    return require_firebase_user(authorization, cfg.auth_mode, cfg.firebase_credentials_path, cfg.firebase_project_id)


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
    def ask_question(request: AskRequest, user: dict[str, str] = Depends(authenticated_user)) -> AnswerResponse:
        """Orchestrated endpoint: calls Person 1's /internal/retrieve then AnswerEngine."""
        return active_engine.ask_with_retrieval(request, verified_user_role=user["role"])

    return router


def create_app(engine: AnswerEngine | None = None) -> FastAPI:
    """Standalone FastAPI app factory for testing or microservice deployment."""
    app = FastAPI(title="PolicyMesh Answer Generation & Trust Engine")
    active_engine = engine or AnswerEngine()
    app.state.answer_config = active_engine._config
    import os
    origins = [x.strip() for x in os.getenv("CORS_ORIGINS", "").split(",") if x.strip()]
    if origins:
        app.add_middleware(CORSMiddleware, allow_origins=origins,
                           allow_credentials=False,
                           allow_methods=["POST", "OPTIONS"], allow_headers=["Authorization", "Content-Type"])
    app.include_router(create_answer_router(active_engine))
    return app
