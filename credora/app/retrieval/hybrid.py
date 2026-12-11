from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from sqlalchemy.orm import Session

from app.auth.rbac import is_record_authorized
from app.models import ChunkRecord
from app.retrieval.bm25 import BM25Retriever, is_temporally_valid
from app.retrieval.embeddings import EmbeddingProvider
from app.retrieval.qdrant_store import QdrantVectorStore
from app.schemas import Citation, UserContext


@dataclass
class RetrievedChunk:
    chunk_id: str
    document_id: str
    document_title: str
    text: str
    page_number: int
    section: str
    clause_id: str | None
    scheme: str | None
    department: str | None
    effective_from: str | None
    effective_to: str | None
    approval_status: str
    dense_score: float
    sparse_score: float
    hybrid_score: float

    def to_citation(self) -> Citation:
        snippet = self.text if len(self.text) <= 320 else self.text[:317].rstrip() + "..."
        return Citation(
            chunk_id=self.chunk_id,
            document_id=self.document_id,
            document_title=self.document_title,
            page_number=self.page_number,
            section=self.section,
            clause_id=self.clause_id,
            snippet=snippet,
            retrieval_score=round(self.hybrid_score, 4),
            dense_score=round(self.dense_score, 4),
            sparse_score=round(self.sparse_score, 4),
            effective_from=self.effective_from,
            effective_to=self.effective_to,
            approval_status=self.approval_status,
        )


class HybridRetriever:
    """Hybrid Dense (Qdrant) + Sparse (BM25) retriever with RRF and pre-retrieval RBAC."""

    def __init__(
        self,
        embedder: EmbeddingProvider,
        qdrant_store: QdrantVectorStore,
        bm25: BM25Retriever | None = None,
    ) -> None:
        self.embedder = embedder
        self.qdrant_store = qdrant_store
        self.bm25 = bm25 or BM25Retriever()

    def retrieve(
        self,
        db: Session,
        query: str,
        user: UserContext,
        top_k: int = 6,
        scheme: str | None = None,
        department: str | None = None,
        reference_date: str | None = None,
        include_pending: bool = False,
    ) -> list[RetrievedChunk]:
        all_chunks = db.query(ChunkRecord).all()
        if not all_chunks:
            return []

        chunk_map: dict[str, ChunkRecord] = {c.chunk_id: c for c in all_chunks}
        candidate_k = max(top_k * 3, 15)

        query_vec = self.embedder.embed_query(query)
        dense_hits = self.qdrant_store.search(
            query_vector=query_vec,
            user=user,
            top_k=candidate_k,
            scheme=scheme,
            department=department,
            reference_date=reference_date,
            include_pending=include_pending,
        )
        sparse_hits = self.bm25.search(
            query=query,
            chunks=all_chunks,
            user=user,
            top_k=candidate_k,
            scheme=scheme,
            department=department,
            reference_date=reference_date,
            include_pending=include_pending,
        )

        dense_ranks: dict[str, tuple[int, float, dict[str, Any]]] = {
            hit.chunk_id: (idx + 1, hit.score, hit.payload) for idx, hit in enumerate(dense_hits)
        }
        sparse_ranks: dict[str, tuple[int, float]] = {
            hit.chunk.chunk_id: (idx + 1, hit.score) for idx, hit in enumerate(sparse_hits)
        }

        candidate_ids = set(dense_ranks.keys()) | set(sparse_ranks.keys())
        if not candidate_ids:
            return []

        rrf_k = 60.0
        max_rrf = (1.0 / (rrf_k + 1.0)) * 2.0
        allowed_statuses = {"approved", "pending"} if (include_pending and user.role == "admin") else {"approved"}

        results: list[RetrievedChunk] = []
        for cid in candidate_ids:
            record = chunk_map.get(cid)
            if record is None:
                continue
            # Final defense-in-depth RBAC + temporal + approval check
            if not is_record_authorized(user, record.allowed_roles, record.allowed_departments):
                continue
            if record.approval_status not in allowed_statuses:
                continue
            if not is_temporally_valid(record.effective_from, record.effective_to, reference_date):
                continue

            d_rank, d_score, _ = dense_ranks.get(cid, (10_000, 0.0, {}))
            s_rank, s_score = sparse_ranks.get(cid, (10_000, 0.0))

            rrf_score = 0.0
            if cid in dense_ranks:
                rrf_score += 1.0 / (rrf_k + d_rank)
            if cid in sparse_ranks:
                rrf_score += 1.0 / (rrf_k + s_rank)
            norm_rrf = rrf_score / max_rrf

            # Blend calibrated similarity scores with RRF rank agreement
            base_score = 0.45 * d_score + 0.40 * s_score + 0.15 * norm_rrf

            # Small contextual boost when chunk explicitly matches requested scheme or department
            context_boost = 0.0
            if scheme and record.scheme and record.scheme.lower() == scheme.lower():
                context_boost += 0.05
            if department and record.department and record.department.lower() == department.lower():
                context_boost += 0.05

            hybrid_score = min(1.0, round(base_score + context_boost, 6))
            results.append(
                RetrievedChunk(
                    chunk_id=record.chunk_id,
                    document_id=record.document_id,
                    document_title=record.document_title,
                    text=record.text,
                    page_number=record.page_number,
                    section=record.section,
                    clause_id=record.clause_id,
                    scheme=record.scheme,
                    department=record.department,
                    effective_from=record.effective_from,
                    effective_to=record.effective_to,
                    approval_status=record.approval_status,
                    dense_score=d_score,
                    sparse_score=s_score,
                    hybrid_score=hybrid_score,
                )
            )

        results.sort(key=lambda r: r.hybrid_score, reverse=True)
        return results[:top_k]
