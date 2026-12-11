from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient

from backend.app.api.dependencies import require_internal_service_token
from backend.app.api.routes.retrieval import router
from backend.app.config import get_settings
from backend.app.main import create_app
from backend.app.models.document import ChunkRecord, DocumentRecord

def make_test_app(token):
    app=FastAPI()
    app.state.settings=SimpleNamespace(internal_service_token=token)
    app.state.retrieval=Mock()
    app.state.retrieval.search.return_value={
        "query":"test",
        "results":[],
        "retrieval_metadata":{
            "dense_enabled":False,"bm25_enabled":False,"hybrid_enabled":True,
            "reranking_enabled":False,"reranking_applied":False,"candidate_count":0,
            "returned_count":0,"source_document_count":0,"multiple_source_documents":False,
            "evidence_empty":True,"conflicting_versions":False,
        },
    }
    @app.middleware("http")
    async def role_middleware(request: Request, call_next):
        request.state.role=request.headers.get("X-PolicyMesh-Role","customer")
        return await call_next(request)
    app.include_router(router)
    return app

def test_missing_token_rejected_before_retrieval():
    app=make_test_app("expected-secret")
    response=TestClient(app).post("/internal/retrieve",json={"query":"test"})
    assert response.status_code==401
    assert app.state.retrieval.search.call_count==0
    assert "expected-secret" not in response.text

def test_invalid_and_empty_token_rejected():
    app=make_test_app("expected-secret")
    client=TestClient(app)
    for supplied in ("invalid-value", ""):
        response=client.post("/internal/retrieve",headers={"X-Service-Token":supplied},json={"query":"test"})
        assert response.status_code==401
    assert app.state.retrieval.search.call_count==0

def test_valid_token_executes_and_preserves_response_shape():
    app=make_test_app("expected-secret")
    response=TestClient(app).post("/internal/retrieve",headers={"X-Service-Token":"expected-secret"},json={"query":"test"})
    assert response.status_code==200
    assert response.json()["retrieval_metadata"]["evidence_empty"] is True
    assert app.state.retrieval.search.call_count==1

def test_unconfigured_development_returns_503():
    app=make_test_app(None)
    response=TestClient(app).post("/internal/retrieve",json={"query":"test"})
    assert response.status_code==503
    assert "token" not in response.text.lower()
    assert app.state.retrieval.search.call_count==0

def test_production_missing_token_fails_startup(monkeypatch, tmp_path):
    monkeypatch.setenv("APP_ENV","production")
    monkeypatch.delenv("INTERNAL_SERVICE_TOKEN",raising=False)
    monkeypatch.setenv("DATA_DIR",str(tmp_path))
    monkeypatch.setenv("ENABLE_RERANKING","false")
    monkeypatch.setenv("EMBEDDING_MODEL_NAME","__missing_local_model__")
    get_settings.cache_clear()
    with pytest.raises(RuntimeError,match="INTERNAL_SERVICE_TOKEN"):
        create_app()
    get_settings.cache_clear()

def test_supplied_token_never_appears_in_error():
    secret="super-secret-value"
    app=make_test_app(secret)
    response=TestClient(app).post("/internal/retrieve",headers={"X-Service-Token":"attacker-secret"},json={"query":"test"})
    assert response.status_code==401
    assert secret not in response.text and "attacker-secret" not in response.text

def test_production_ignores_development_role_header(monkeypatch, tmp_path):
    monkeypatch.setenv("APP_ENV","production")
    monkeypatch.setenv("INTERNAL_SERVICE_TOKEN","production-secret")
    monkeypatch.setenv("DATA_DIR",str(tmp_path))
    monkeypatch.setenv("ENABLE_RERANKING","false")
    monkeypatch.setenv("EMBEDDING_MODEL_NAME","__missing_local_model__")
    get_settings.cache_clear()
    app=create_app()
    doc=DocumentRecord(document_id="management-doc",document_title="Management Only",filename="management.txt",file_hash="hash",access_level="management",allowed_roles=["management"],chunk_count=1)
    chunk=ChunkRecord(chunk_id="management-doc:0",document_id=doc.document_id,document_title=doc.document_title,text="management-only escalation secret",chunk_index=0,access_level="management",allowed_roles=["management"])
    app.state.metadata.documents[doc.document_id]=doc
    app.state.metadata.chunks[chunk.chunk_id]=chunk
    app.state.metadata.save(); app.state.indexes.rebuild()
    response=TestClient(app).post("/internal/retrieve",headers={"X-Service-Token":"production-secret","X-PolicyMesh-Role":"management"},json={"query":"escalation secret"})
    assert response.status_code==200
    assert response.json()["results"]==[]
    get_settings.cache_clear()
