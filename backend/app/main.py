import logging
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from .config import get_settings
from .storage.metadata_store import MetadataStore
from .retrieval.embeddings import EmbeddingService
from .retrieval.reranker import Reranker
from .retrieval.vector_store import VectorStore
from .storage.index_manager import IndexManager
from .retrieval.hybrid_retriever import HybridRetriever
from .retrieval.retrieval_service import RetrievalService
from .ingestion.ingestion_service import IngestionService
from .api.routes import health,documents,retrieval
logging.basicConfig(level=logging.INFO)
def create_app() -> FastAPI:
    settings=get_settings(); app=FastAPI(title="PolicyMesh Document Intelligence",version="1.0.0")
    origins=[x.strip() for x in settings.cors_origins.split(",") if x.strip()]
    if origins:
        app.add_middleware(CORSMiddleware, allow_origins=origins, allow_credentials=False,
                           allow_methods=["GET", "POST", "OPTIONS"], allow_headers=["*"])
    if settings.app_env.lower() == "production" and not (settings.internal_service_token or "").strip():
        raise RuntimeError("INTERNAL_SERVICE_TOKEN must be configured in production")
    metadata=MetadataStore(settings.metadata_path); embeddings=EmbeddingService(settings.embedding_model_name); vectors=VectorStore(settings.index_dir/"vectors.faiss"); indexes=IndexManager(metadata,embeddings,vectors); indexes.rebuild(); reranker=Reranker(settings.reranker_model_name,settings.enable_reranking)
    app.state.settings=settings; app.state.metadata=metadata; app.state.embeddings=embeddings; app.state.vectors=vectors; app.state.indexes=indexes; app.state.reranker=reranker; app.state.ingestion=IngestionService(settings,metadata,indexes); app.state.retrieval=RetrievalService(metadata,HybridRetriever(embeddings,vectors,indexes.bm25,settings.rrf_k),reranker)
    @app.middleware("http")
    async def role_middleware(request: Request, call_next):
        request.state.role=request.headers.get("X-PolicyMesh-Role","customer") if settings.dev_role_header_enabled and settings.app_env!="production" else "customer"
        return await call_next(request)
    app.include_router(health.router); app.include_router(documents.router); app.include_router(retrieval.router); return app
app=create_app()
