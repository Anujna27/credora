from datetime import date
from pydantic import BaseModel, Field
from .document import ChunkRecord
class RetrievalFilters(BaseModel):
    bank: str | None = None; product: str | None = None; region: str | None = None; category: str | None = None; issuing_authority: str | None = None; effective_on: date | None = None
class RetrievalRequest(BaseModel):
    query: str = Field(min_length=1, max_length=2000); top_k: int = Field(default=5, ge=1, le=100); candidate_k: int = Field(default=20, ge=1, le=500); rerank: bool = False; filters: RetrievalFilters | None = None
class RetrievalResult(ChunkRecord):
    dense_score: float | None = None; bm25_score: float | None = None; rrf_score: float = 0.0; rerank_score: float | None = None
class RetrievalMetadata(BaseModel):
    dense_enabled: bool; bm25_enabled: bool; hybrid_enabled: bool; reranking_enabled: bool; reranking_applied: bool; candidate_count: int; returned_count: int; source_document_count: int; multiple_source_documents: bool; evidence_empty: bool; conflicting_versions: bool
class RetrievalResponse(BaseModel):
    query: str; results: list[RetrievalResult]; retrieval_metadata: RetrievalMetadata
