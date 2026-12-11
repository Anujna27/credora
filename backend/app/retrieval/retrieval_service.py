from collections import defaultdict
from ..models.retrieval import RetrievalResponse, RetrievalMetadata, RetrievalResult
class RetrievalService:
    def __init__(self, store, hybrid, reranker): self.store=store; self.hybrid=hybrid; self.reranker=reranker
    def search(self, request, role):
        pairs=self.hybrid.retrieve(request.query,list(self.store.chunks.values()),role,request.filters,request.candidate_k); applied=False
        if request.rerank and self.reranker.available and pairs:
            scores=self.reranker.score(request.query,[c.text for c,_ in pairs]); pairs=[(c,{**s,"rerank_score":r}) for (c,s),r in zip(pairs,scores)]; pairs.sort(key=lambda x:x[1]["rerank_score"],reverse=True); applied=True
        results=[RetrievalResult(**c.model_dump(),**scores) for c,scores in pairs[:request.top_k]]; docs={r.document_id for r in results}; versions=defaultdict(set)
        for r in results: versions[r.document_id].add(r.document_version)
        meta=RetrievalMetadata(dense_enabled=self.hybrid.embeddings.available,bm25_enabled=self.hybrid.bm25.index is not None,hybrid_enabled=True,reranking_enabled=self.reranker.enabled,reranking_applied=applied,candidate_count=len(pairs),returned_count=len(results),source_document_count=len(docs),multiple_source_documents=len(docs)>1,evidence_empty=not results,conflicting_versions=any(len(v)>1 for v in versions.values()))
        return RetrievalResponse(query=request.query,results=results,retrieval_metadata=meta)
