from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Literal

from dotenv import load_dotenv
from pydantic import BaseModel, Field, field_validator, model_validator

load_dotenv()


class Settings(BaseModel):
    app_name: str = Field(default_factory=lambda: os.getenv("APP_NAME", "HST-02 Reasoning & Verification Engine"))
    app_env: Literal["development", "test", "staging", "production"] = Field(
        default_factory=lambda: os.getenv("APP_ENV", "development").lower()  # type: ignore[arg-type]
    )
    host: str = Field(default_factory=lambda: os.getenv("HOST", "0.0.0.0"))
    port: int = Field(default_factory=lambda: int(os.getenv("PORT", "8003")))

    database_url: str = Field(default_factory=lambda: os.getenv("DATABASE_URL", "sqlite:///./data/hst02_person3.db"))

    qdrant_url: str = Field(default_factory=lambda: os.getenv("QDRANT_URL", "").strip())
    qdrant_api_key: str = Field(default_factory=lambda: os.getenv("QDRANT_API_KEY", "").strip())
    qdrant_local_path: str = Field(default_factory=lambda: os.getenv("QDRANT_LOCAL_PATH", "./data/qdrant").strip())
    qdrant_collection: str = Field(default_factory=lambda: os.getenv("QDRANT_COLLECTION", "hst02_institutional_chunks"))
    embedding_dim: int = Field(default_factory=lambda: int(os.getenv("EMBEDDING_DIM", "256")))

    embedding_provider: Literal["local_svd", "ollama", "openai_compatible"] = Field(
        default_factory=lambda: os.getenv("EMBEDDING_PROVIDER", "local_svd").lower()  # type: ignore[arg-type]
    )
    llm_provider: Literal["deterministic", "ollama", "anthropic", "openai_compatible"] = Field(
        default_factory=lambda: os.getenv("LLM_PROVIDER", "deterministic").lower()  # type: ignore[arg-type]
    )
    ollama_base_url: str = Field(default_factory=lambda: os.getenv("OLLAMA_BASE_URL", "http://localhost:11434").rstrip("/"))
    ollama_model: str = Field(default_factory=lambda: os.getenv("OLLAMA_MODEL", "gemma3:latest"))
    ollama_embed_model: str = Field(default_factory=lambda: os.getenv("OLLAMA_EMBED_MODEL", "nomic-embed-text"))
    anthropic_api_key: str = Field(default_factory=lambda: os.getenv("ANTHROPIC_API_KEY", "").strip())
    anthropic_model: str = Field(default_factory=lambda: os.getenv("ANTHROPIC_MODEL", "claude-3-5-sonnet-latest"))
    openai_api_key: str = Field(default_factory=lambda: os.getenv("OPENAI_API_KEY", "").strip())
    openai_base_url: str = Field(default_factory=lambda: os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/"))
    openai_model: str = Field(default_factory=lambda: os.getenv("OPENAI_MODEL", "gpt-4o-mini"))

    auth_mode: Literal["strict_jwt", "firebase_or_jwt", "dev_headers"] = Field(
        default_factory=lambda: os.getenv("AUTH_MODE", "firebase_or_jwt").lower()  # type: ignore[arg-type]
    )
    jwt_secret: str = Field(default_factory=lambda: os.getenv("JWT_SECRET", "dev-only-insecure-secret-change-in-prod"))
    jwt_algorithm: str = Field(default_factory=lambda: os.getenv("JWT_ALGORITHM", "HS256"))
    firebase_credentials_path: str = Field(default_factory=lambda: os.getenv("FIREBASE_CREDENTIALS_PATH", "").strip())
    internal_service_token: str = Field(default_factory=lambda: os.getenv("INTERNAL_SERVICE_TOKEN", "").strip())

    person1_api_url: str = Field(default_factory=lambda: os.getenv("PERSON1_API_URL", "").strip().rstrip("/"))
    person1_api_key: str = Field(default_factory=lambda: os.getenv("PERSON1_API_KEY", "").strip())
    person2_api_url: str = Field(default_factory=lambda: os.getenv("PERSON2_API_URL", "").strip().rstrip("/"))
    person2_api_key: str = Field(default_factory=lambda: os.getenv("PERSON2_API_KEY", "").strip())
    integration_timeout_seconds: float = Field(default_factory=lambda: float(os.getenv("INTEGRATION_TIMEOUT_SECONDS", "5.0")))
    strict_person2_required: bool = Field(default_factory=lambda: os.getenv("STRICT_PERSON2_REQUIRED", "false").lower() == "true")

    conformal_alpha: float = Field(default_factory=lambda: float(os.getenv("CONFORMAL_ALPHA", "0.10")))
    min_retrieval_score: float = Field(default_factory=lambda: float(os.getenv("MIN_RETRIEVAL_SCORE", "0.18")))
    min_evidence_coverage: float = Field(default_factory=lambda: float(os.getenv("MIN_EVIDENCE_COVERAGE", "0.50")))
    cors_origins: list[str] = Field(
        default_factory=lambda: [
            origin.strip()
            for origin in os.getenv("CORS_ORIGINS", "http://localhost:5173,http://localhost:3000,http://localhost:8000").split(",")
            if origin.strip()
        ]
    )

    @field_validator("conformal_alpha")
    @classmethod
    def validate_alpha(cls, value: float) -> float:
        if not (0.0 < value < 1.0):
            raise ValueError("CONFORMAL_ALPHA must be strictly between 0 and 1.")
        return value

    @field_validator("embedding_dim")
    @classmethod
    def validate_embedding_dim(cls, value: int) -> int:
        if value < 32 or value > 4096:
            raise ValueError("EMBEDDING_DIM must be between 32 and 4096.")
        return value

    @model_validator(mode="after")
    def validate_security_invariants(self) -> "Settings":
        if self.app_env == "production" and self.auth_mode == "dev_headers":
            raise ValueError("AUTH_MODE=dev_headers is forbidden when APP_ENV=production.")
        if self.app_env == "production" and len(self.jwt_secret) < 32:
            raise ValueError("JWT_SECRET must be at least 32 characters in production.")
        if self.app_env == "production" and not self.internal_service_token:
            raise ValueError("INTERNAL_SERVICE_TOKEN is required in production.")
        if self.database_url.startswith("sqlite:///./"):
            db_rel = self.database_url.replace("sqlite:///./", "", 1)
            Path(db_rel).parent.mkdir(parents=True, exist_ok=True)
        if not self.qdrant_url and self.qdrant_local_path and self.qdrant_local_path != ":memory:":
            Path(self.qdrant_local_path).mkdir(parents=True, exist_ok=True)
        return self


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
