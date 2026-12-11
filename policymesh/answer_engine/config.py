"""Centralized environment-based configuration for the Answer Generation Engine."""

from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class AnswerEngineConfig:
    """Configuration loaded from environment variables. Never hardcodes secrets."""

    gemini_api_key: str | None = None
    gemini_model: str = "gemini-2.5-flash"
    gemini_base_url: str = "https://generativelanguage.googleapis.com/v1beta"
    timeout_seconds: float = 20.0
    temperature: float = 0.1
    max_output_tokens: int = 1200
    min_retrieval_score: float = 0.35
    high_relevance_score: float = 0.70
    log_level: str = "INFO"
    retrieval_base_url: str = "http://localhost:8001"
    retrieval_timeout_seconds: float = 10.0
    internal_service_token: str | None = None
    llm_provider: str = "ollama"
    ollama_base_url: str = "http://localhost:11434"
    # Provisional local development default; keep this explicit and configurable.
    ollama_model: str = "qwen2.5:3b"
    cors_origins: str = ""
    auth_mode: str = "firebase_or_jwt"
    firebase_credentials_path: str = ""
    firebase_project_id: str = ""

    @classmethod
    def from_env(cls) -> "AnswerEngineConfig":
        """Load configuration from environment variables."""
        return cls(
            llm_provider=os.getenv("LLM_PROVIDER", "ollama").strip().lower(),
            ollama_base_url=os.getenv("OLLAMA_BASE_URL", "http://localhost:11434"),
            ollama_model=os.getenv("OLLAMA_MODEL", "qwen2.5:3b"),
            cors_origins=os.getenv("CORS_ORIGINS", ""),
            auth_mode=os.getenv("AUTH_MODE", "firebase_or_jwt").strip().lower(),
            firebase_credentials_path=os.getenv("FIREBASE_CREDENTIALS_PATH", "").strip(),
            firebase_project_id=os.getenv("FIREBASE_PROJECT_ID", "").strip(),
            gemini_api_key=os.getenv("GEMINI_API_KEY") or None,
            gemini_model=os.getenv("GEMINI_MODEL", "gemini-2.5-flash"),
            gemini_base_url=os.getenv(
                "GEMINI_BASE_URL",
                "https://generativelanguage.googleapis.com/v1beta",
            ),
            timeout_seconds=float(os.getenv("GEMINI_TIMEOUT_SECONDS", "20.0")),
            temperature=float(os.getenv("GEMINI_TEMPERATURE", "0.1")),
            max_output_tokens=int(os.getenv("GEMINI_MAX_OUTPUT_TOKENS", "1200")),
            min_retrieval_score=float(os.getenv("MIN_RETRIEVAL_SCORE", "0.35")),
            high_relevance_score=float(os.getenv("HIGH_RETRIEVAL_SCORE", "0.70")),
            log_level=os.getenv("LOG_LEVEL", "INFO"),
            retrieval_base_url=os.getenv("RETRIEVAL_BASE_URL", "http://localhost:8001"),
            retrieval_timeout_seconds=float(os.getenv("RETRIEVAL_TIMEOUT_SECONDS", "10.0")),
            internal_service_token=os.getenv("INTERNAL_SERVICE_TOKEN") or None,
        )
