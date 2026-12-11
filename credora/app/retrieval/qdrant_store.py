from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Any

from qdrant_client import QdrantClient, models

from app.auth.rbac import is_record_authorized
from app.config import Settings, get_settings
from app.retrieval.bm25 import is_temporally_valid
from app.schemas import ChunkIngestItem, UserContext


@dataclass
class DenseHit:
    chunk_id: str
    score: float
    payload: dict[str, Any]


def chunk_uuid(chunk_id: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"hst02-chunk:{chunk_id}"))


class QdrantVectorStore:
    """Qdrant vector store with pre-retrieval RBAC payload filtering."""

    def __init__(self, settings: Settings | None = None, client: QdrantClient | None = None) -> None:
        self.settings = settings or get_settings()
        self.collection_name = self.settings.qdrant_collection
        self.embedding_dim = self.settings.embedding_dim

        if client is not None:
            self.client = client
            self.mode = "injected"
        elif self.settings.qdrant_url:
            self.client = QdrantClient(
                url=self.settings.qdrant_url,
                api_key=self.settings.qdrant_api_key or None,
                timeout=self.settings.integration_timeout_seconds,
            )
            self.mode = "remote"
        elif self.settings.qdrant_local_path == ":memory:":
            self.client = QdrantClient(":memory:")
            self.mode = "memory"
        else:
            self.client = QdrantClient(path=self.settings.qdrant_local_path)
            self.mode = "local_disk"

        self.ensure_collection()

    def ensure_collection(self) -> None:
        if not self.client.collection_exists(self.collection_name):
            self.client.create_collection(
                collection_name=self.collection_name,
                vectors_config=models.VectorParams(
                    size=self.embedding_dim,
                    distance=models.Distance.COSINE,
                ),
            )

    def upsert_chunks(self, chunks: list[ChunkIngestItem], vectors: list[list[float]]) -> int:
        if not chunks:
            return 0
        if len(chunks) != len(vectors):
            raise ValueError("Chunks and vectors length mismatch.")
        self.ensure_collection()
        points: list[models.PointStruct] = []
        for chunk, vec in zip(chunks, vectors):
            payload = {
                "chunk_id": chunk.chunk_id,
                "document_id": chunk.document_id,
                "document_title": chunk.document_title,
                "text": chunk.text,
                "page_number": chunk.page_number,
                "section": chunk.section,
                "clause_id": chunk.clause_id,
                "scheme": chunk.scheme,
                "department": chunk.department,
                "effective_from": chunk.effective_from,
                "effective_to": chunk.effective_to,
                "approval_status": chunk.approval_status,
                "allowed_roles": [r.lower() for r in chunk.allowed_roles],
                "allowed_departments": [d.lower() for d in chunk.allowed_departments],
            }
            points.append(
                models.PointStruct(
                    id=chunk_uuid(chunk.chunk_id),
                    vector=vec,
                    payload=payload,
                )
            )
        self.client.upsert(collection_name=self.collection_name, points=points, wait=True)
        return len(points)

    def delete_document(self, document_id: str) -> None:
        if not self.client.collection_exists(self.collection_name):
            return
        self.client.delete(
            collection_name=self.collection_name,
            points_selector=models.FilterSelector(
                filter=models.Filter(
                    must=[
                        models.FieldCondition(
                            key="document_id",
                            match=models.MatchValue(value=document_id),
                        )
                    ]
                )
            ),
            wait=True,
        )

    def count_points(self) -> int:
        if not self.client.collection_exists(self.collection_name):
            return 0
        info = self.client.get_collection(self.collection_name)
        return int(info.points_count or 0)

    def search(
        self,
        query_vector: list[float],
        user: UserContext,
        top_k: int = 10,
        scheme: str | None = None,
        department: str | None = None,
        reference_date: str | None = None,
        include_pending: bool = False,
    ) -> list[DenseHit]:
        if not self.client.collection_exists(self.collection_name):
            return []

        allowed_statuses = ["approved", "pending"] if (include_pending and user.role == "admin") else ["approved"]
        must_conditions: list[models.Condition] = [
            models.FieldCondition(
                key="allowed_roles",
                match=models.MatchAny(any=[user.role.lower()]),
            ),
            models.FieldCondition(
                key="approval_status",
                match=models.MatchAny(any=allowed_statuses),
            ),
        ]

        # Fetch slightly more candidates so post-filters for optional scheme/department/date keep top_k
        fetch_limit = max(top_k * 3, 20)
        response = self.client.query_points(
            collection_name=self.collection_name,
            query=query_vector,
            query_filter=models.Filter(must=must_conditions),
            limit=fetch_limit,
            with_payload=True,
        )

        hits: list[DenseHit] = []
        for point in response.points:
            payload = dict(point.payload or {})
            # Defense-in-depth RBAC verification
            if not is_record_authorized(
                user,
                payload.get("allowed_roles"),
                payload.get("allowed_departments"),
            ):
                continue
            p_scheme = payload.get("scheme")
            if scheme and p_scheme and str(p_scheme).lower() != scheme.lower():
                continue
            p_dept = payload.get("department")
            if department and p_dept and str(p_dept).lower() != department.lower():
                continue
            if not is_temporally_valid(payload.get("effective_from"), payload.get("effective_to"), reference_date):
                continue

            score = max(0.0, min(1.0, float(point.score)))
            hits.append(
                DenseHit(
                    chunk_id=str(payload.get("chunk_id", point.id)),
                    score=round(score, 6),
                    payload=payload,
                )
            )
            if len(hits) >= top_k:
                break
        return hits
