"""HTTP client and schema adapter for Person 1's POST /internal/retrieve."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import date
from typing import Any, Protocol

import httpx
import re

from .config import AnswerEngineConfig
from .schemas import RetrievedChunk

logger = logging.getLogger(__name__)


class RetrievalError(RuntimeError):
    """Raised when Person 1's retrieval service fails or returns invalid data."""


class RetrievalTimeoutError(RetrievalError):
    """Raised when Person 1's retrieval request times out."""


@dataclass(frozen=True)
class RetrievalResult:
    """Mapped retrieval output including any malformed-chunk count."""

    chunks: list[RetrievedChunk]
    malformed_count: int = 0


class RetrievalClient(Protocol):
    """Protocol for calling Person 1's retrieval backend."""

    def retrieve(
        self,
        query: str,
        user_role: str = "customer",
        top_k: int = 5,
        filters: dict[str, Any] | None = None,
    ) -> RetrievalResult:
        """Fetch authorized, provenance-preserving chunks for a query."""
        ...


def _parse_optional_date(value: Any) -> date | None:
    if value is None or value == "":
        return None
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value).strip())
    except ValueError:
        return None


_RELEVANCE_STOPWORDS = {
    "a", "an", "and", "are", "be", "for", "how", "is", "of", "on", "or",
    "the", "to", "what", "when", "where", "which", "who", "why", "with",
}


def _lexical_coverage(raw_chunk: dict[str, Any], query: str) -> float:
    """Return query-term coverage for BM25's corpus-dependent score scale."""
    if not query:
        return 0.0
    query_terms = {
        token for token in re.findall(r"[a-z0-9]+", query.lower())
        if token not in _RELEVANCE_STOPWORDS and len(token) > 1
    }
    evidence = " ".join(
        str(raw_chunk.get(key) or "")
        for key in ("document_title", "text", "content", "section")
    )
    evidence_terms = set(re.findall(r"[a-z0-9]+", evidence.lower()))
    return len(query_terms & evidence_terms) / len(query_terms) if query_terms else 0.0


def _extract_score(raw_chunk: dict[str, Any], query: str = "") -> float:
    """Extract and normalize retrieval score to [0.0, 1.0] across retriever types."""
    for key in ("retrieval_score", "rerank_score", "score", "dense_score"):
        val = raw_chunk.get(key)
        if isinstance(val, (int, float)):
            return max(0.0, min(1.0, float(val)))

    bm25_val = raw_chunk.get("bm25_score")
    if isinstance(bm25_val, (int, float)):
        score = max(0.0, float(bm25_val))
        if score <= 1.0:
            normalized = score
        else:
            normalized = score / (score + 1.0)
        # BM25's absolute value changes with corpus size and term frequency. Use
        # query-term coverage as a separate bounded relevance signal, not as a
        # confidence score, and retain the raw bm25_score in the source payload.
        return max(normalized, _lexical_coverage(raw_chunk, query)) if score > 0 else 0.0

    rrf_val = raw_chunk.get("rrf_score")
    if isinstance(rrf_val, (int, float)):
        return max(0.0, min(1.0, float(rrf_val) * 30.0))

    return 0.0


def map_retrieval_response(payload: Any, trust_server_rbac: bool = False) -> RetrievalResult:
    """Map Person 1's /internal/retrieve JSON payload to RetrievedChunk list.

    Fails closed on authorization by default: only chunks explicitly marked authorized
    receive is_authorized=True, unless trust_server_rbac=True is passed by the
    authenticated HttpRetrievalClient (since Person 1 enforces RBAC server-side and
    omits is_authorized from RetrievalResult).
    """
    if not isinstance(payload, dict):
        raise RetrievalError("Retrieval response must be a JSON object.")

    raw_items = payload.get("chunks")
    if raw_items is None:
        raw_items = payload.get("results")
    if not isinstance(raw_items, list):
        raise RetrievalError("Retrieval response missing 'chunks' or 'results' list.")

    mapped: list[RetrievedChunk] = []
    malformed_count = 0

    for item in raw_items:
        if not isinstance(item, dict):
            malformed_count += 1
            continue

        chunk_id = str(item.get("chunk_id", "")).strip()
        document_id = str(item.get("document_id", "")).strip()
        document_title = str(item.get("document_title", "")).strip()
        text = str(item.get("text") or item.get("content") or "").strip()

        if not chunk_id or not document_id or not document_title or not text:
            malformed_count += 1
            continue

        # Fail closed unless called from authenticated HttpRetrievalClient (trust_server_rbac=True)
        raw_auth = item.get("is_authorized")
        if raw_auth is None:
            raw_auth = item.get("authorized")
        if raw_auth is None:
            is_authorized = trust_server_rbac
        else:
            is_authorized = raw_auth is True

        page_val = item.get("page") if item.get("page") is not None else item.get("page_start")
        page = page_val if isinstance(page_val, int) and page_val >= 1 else None

        section_val = item.get("section")
        section = str(section_val).strip() if section_val is not None else None

        version_val = item.get("document_version") or item.get("version")
        document_version = str(version_val).strip() if version_val is not None else None

        mapped.append(
            RetrievedChunk(
                chunk_id=chunk_id,
                document_id=document_id,
                document_title=document_title,
                text=text,
                page=page,
                section=section,
                retrieval_score=_extract_score(item, query=str(payload.get("query") or "")),
                document_version=document_version,
                effective_from=_parse_optional_date(item.get("effective_from")),
                valid_to=_parse_optional_date(item.get("valid_to")),
                is_authorized=is_authorized,
                metadata=item.get("metadata") if isinstance(item.get("metadata"), dict) else {},
            )
        )

    return RetrievalResult(chunks=mapped, malformed_count=malformed_count)


class HttpRetrievalClient:
    """HTTP client for Person 1's POST /internal/retrieve endpoint."""

    def __init__(self, config: AnswerEngineConfig) -> None:
        self._config = config

    def retrieve(
        self,
        query: str,
        user_role: str = "customer",
        top_k: int = 5,
        filters: dict[str, Any] | None = None,
    ) -> RetrievalResult:
        """Call Person 1's /internal/retrieve with service-to-service auth."""
        if not self._config.internal_service_token:
            raise RetrievalError("INTERNAL_SERVICE_TOKEN is not configured.")

        url = f"{self._config.retrieval_base_url.rstrip('/')}/internal/retrieve"
        headers: dict[str, str] = {
            "Content-Type": "application/json",
            "X-Service-Token": self._config.internal_service_token,
        }

        payload = {
            "query": query,
            "user_role": user_role,
            "top_k": top_k,
            "filters": filters or {},
        }

        try:
            with httpx.Client(timeout=self._config.retrieval_timeout_seconds) as client:
                response = client.post(url, json=payload, headers=headers)
        except httpx.TimeoutException as exc:
            logger.warning("Retrieval API timed out after %.1fs", self._config.retrieval_timeout_seconds)
            raise RetrievalTimeoutError("Retrieval service timed out.") from exc
        except httpx.HTTPError as exc:
            logger.warning("Retrieval API HTTP error: %s", type(exc).__name__)
            raise RetrievalError(f"Retrieval service transport error: {type(exc).__name__}") from exc

        if response.status_code >= 400:
            logger.warning("Retrieval API returned status %d", response.status_code)
            raise RetrievalError(f"Retrieval service error (HTTP {response.status_code}).")

        try:
            data = response.json()
        except ValueError as exc:
            raise RetrievalError("Retrieval service returned non-JSON body.") from exc

        return map_retrieval_response(data, trust_server_rbac=True)
