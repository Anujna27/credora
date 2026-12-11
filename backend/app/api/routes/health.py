from fastapi import APIRouter, Request
router=APIRouter()
@router.get("/health")
def health(request: Request):
    s=request.app.state
    return {"status":"ok","embedding_model_loaded":s.embeddings.available,"faiss_index_loaded":s.vectors.ready,"faiss_error":s.vectors.error,"indexed_documents":len(s.metadata.documents),"indexed_chunks":len(s.metadata.chunks),"bm25_ready":s.indexes.bm25.index is not None,"reranking_available":s.reranker.available}
