from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date

from rank_bm25 import BM25Okapi

from app.auth.rbac import is_record_authorized
from app.models import ChunkRecord
from app.schemas import UserContext

_TOKEN_RE = re.compile(r"[a-zA-Z0-9]+(?:[._-][a-zA-Z0-9]+)*")


def tokenize_institutional(text: str) -> list[str]:
    return [tok.lower() for tok in _TOKEN_RE.findall(text)]


def is_temporally_valid(effective_from: str | None, effective_to: str | None, reference_date: str | None) -> bool:
    if not reference_date:
        return True
    try:
        ref = date.fromisoformat(reference_date)
        if effective_from and ref < date.fromisoformat(effective_from):
            return False
        if effective_to and ref > date.fromisoformat(effective_to):
            return False
    except ValueError:
        return True
    return True


@dataclass
class SparseHit:
    chunk: ChunkRecord
    score: float


class BM25Retriever:
    """Sparse lexical retriever enforcing RBAC and metadata filters BEFORE scoring."""

    def search(
        self,
        query: str,
        chunks: list[ChunkRecord],
        user: UserContext,
        top_k: int = 10,
        scheme: str | None = None,
        department: str | None = None,
        reference_date: str | None = None,
        include_pending: bool = False,
    ) -> list[SparseHit]:
        allowed_statuses = {"approved", "pending"} if (include_pending and user.role == "admin") else {"approved"}

        authorized_chunks: list[ChunkRecord] = []
        for chunk in chunks:
            if not is_record_authorized(user, chunk.allowed_roles, chunk.allowed_departments):
                continue
            if chunk.approval_status not in allowed_statuses:
                continue
            if scheme and chunk.scheme and chunk.scheme.lower() != scheme.lower():
                continue
            if department and chunk.department and chunk.department.lower() != department.lower():
                continue
            if not is_temporally_valid(chunk.effective_from, chunk.effective_to, reference_date):
                continue
            authorized_chunks.append(chunk)

        if not authorized_chunks:
            return []

        query_tokens = tokenize_institutional(query)
        if not query_tokens:
            return []

        corpus_tokens = [
            tokenize_institutional(f"{c.document_title} {c.section} {c.clause_id or ''} {c.text}")
            for c in authorized_chunks
        ]
        bm25 = BM25Okapi(corpus_tokens)
        raw_scores = bm25.get_scores(query_tokens)

        # Normalize BM25 scores into [0, 1] using query-token overlap + max scaling
        max_score = float(max(raw_scores)) if len(raw_scores) > 0 else 0.0
        query_set = set(query_tokens)
        hits: list[SparseHit] = []
        for chunk, raw, doc_toks in zip(authorized_chunks, raw_scores, corpus_tokens):
            overlap = len(query_set.intersection(doc_toks)) / max(1, len(query_set))
            norm_bm25 = (float(raw) / max_score) if max_score > 0.0 else 0.0
            combined = 0.65 * norm_bm25 + 0.35 * overlap
            if combined > 0.0 and overlap > 0.0:
                hits.append(SparseHit(chunk=chunk, score=round(min(1.0, combined), 6)))

        hits.sort(key=lambda h: h.score, reverse=True)
        return hits[:top_k]
