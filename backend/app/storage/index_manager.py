from ..retrieval.bm25_store import BM25Store
class IndexManager:
    def __init__(self, metadata, embeddings, vectors): self.metadata=metadata; self.embeddings=embeddings; self.vectors=vectors; self.bm25=BM25Store()
    def rebuild(self):
        records=list(self.metadata.chunks.values()); self.bm25.rebuild(records)
        if self.embeddings.available and records: self.vectors.rebuild(self.embeddings.encode([x.text for x in records]),[x.chunk_id for x in records])
        elif not records: self.vectors.ids=[]; self.vectors.index=None
