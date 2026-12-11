from io import BytesIO
from pathlib import Path
from docx import Document
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.app.config import Settings
from backend.app.ingestion.docx_extractor import extract_docx
from backend.app.ingestion.ingestion_service import IngestionService
from backend.app.models.document import DocumentMetadata
from backend.app.models.retrieval import RetrievalRequest
from backend.app.retrieval.bm25_store import BM25Store
from backend.app.retrieval.hybrid_retriever import HybridRetriever
from backend.app.retrieval.retrieval_service import RetrievalService
from backend.app.retrieval.reranker import Reranker
from backend.app.retrieval.vector_store import VectorStore
from backend.app.storage.index_manager import IndexManager
from backend.app.storage.metadata_store import MetadataStore

class UnavailableEmbeddings:
    """Explicitly models the host-blocked native embedding backend."""
    available = False
    error = "native Torch DLL blocked by Windows application control"

def make_docx():
    d=Document(); d.add_heading("Savings Account Fees", level=1); d.add_paragraph("2.1 Monthly maintenance fee. Customers pay no fee when the balance is above 1000."); d.add_paragraph("The fee schedule is synthetic demo data.")
    out=BytesIO(); d.save(out); return out.getvalue()

def setup(tmp_path):
    settings=Settings(data_dir=tmp_path, enable_reranking=False)
    metadata=MetadataStore(settings.metadata_path); embeddings=UnavailableEmbeddings(); vectors=VectorStore(settings.index_dir/"vectors.faiss"); indexes=IndexManager(metadata,embeddings,vectors); indexes.rebuild()
    ingestion=IngestionService(settings,metadata,indexes); hybrid=HybridRetriever(embeddings,vectors,indexes.bm25,60); reranker=Reranker("unused",False); retrieval=RetrievalService(metadata,hybrid,reranker)
    return settings,metadata,indexes,ingestion,retrieval

def test_real_txt_docx_ingestion_duplicate_and_persistence(tmp_path):
    settings,metadata,indexes,ingestion,retrieval=setup(tmp_path)
    meta=DocumentMetadata(document_title="Synthetic Home Loan",category="loan_policy",access_level="customer",allowed_roles=["customer"],product="home_loan",document_version="2025")
    doc,duplicate=ingestion.ingest("home.txt",b"2 Eligibility\n\nApplicants need income proof for a home loan.",meta)
    assert not duplicate and doc.chunk_count >= 1
    same,duplicate=ingestion.ingest("copy.txt",b"2 Eligibility\n\nApplicants need income proof for a home loan.",meta)
    assert duplicate and same.document_id==doc.document_id
    docx_segments=extract_docx(make_docx())
    assert docx_segments[0].heading=="Savings Account Fees"
    restored=MetadataStore(settings.metadata_path)
    assert doc.document_id in restored.documents and restored.chunks

def test_dense_bm25_rrf_filters_access_and_unknown_question(tmp_path):
    settings,metadata,indexes,ingestion,retrieval=setup(tmp_path)
    ingestion.ingest("customer.txt",b"Home loan eligibility requires income proof.",DocumentMetadata(document_title="Customer Policy",category="loan",access_level="customer",allowed_roles=["customer"],product="home_loan"))
    ingestion.ingest("employee.txt",b"Employee-only override for home loan processing.",DocumentMetadata(document_title="Employee Procedure",category="operations",access_level="employee",allowed_roles=["employee"],product="home_loan"))
    ingestion.ingest("management.txt",b"Management escalation process for home loan exceptions.",DocumentMetadata(document_title="Management Procedure",category="operations",access_level="management",allowed_roles=["management"],product="home_loan"))
    customer=retrieval.search(RetrievalRequest(query="home loan",top_k=10,candidate_k=10),"customer")
    assert customer.retrieval_metadata.source_document_count==1
    assert all(r.document_title=="Customer Policy" for r in customer.results)
    employee=retrieval.search(RetrievalRequest(query="home loan",top_k=10,candidate_k=10),"employee")
    assert all(r.document_title!="Management Procedure" for r in employee.results)
    management=retrieval.search(RetrievalRequest(query="home loan",top_k=10,candidate_k=10),"management")
    assert any(r.document_title=="Management Procedure" for r in management.results)
    auditor=retrieval.search(RetrievalRequest(query="home loan",top_k=10,candidate_k=10),"auditor")
    assert all(r.document_title not in {"Employee Procedure","Management Procedure"} for r in auditor.results)
    filtered=retrieval.search(RetrievalRequest(query="home loan",top_k=10,candidate_k=10,filters={"category":"loan"}),"customer")
    assert filtered.results and all(r.category=="loan" for r in filtered.results)
    unknown=retrieval.search(RetrievalRequest(query="quantum pineapple fraud",top_k=5),"customer")
    assert unknown.retrieval_metadata.evidence_empty
    assert all(r.chunk_id in metadata.chunks for r in customer.results)
    assert all(r.rrf_score is not None and r.bm25_score is not None for r in customer.results)
    assert all(r.dense_score is None for r in customer.results)

def test_api_contract_and_security(tmp_path):
    _,metadata,indexes,ingestion,retrieval=setup(tmp_path)
    ingestion.ingest("secret.txt",b"Management-only synthetic procedure.",DocumentMetadata(document_title="Secret",access_level="management",allowed_roles=["management"]))
    app=FastAPI()
    @app.post("/internal/retrieve")
    def retrieve(body: RetrievalRequest): return retrieval.search(body,"customer")
    response=TestClient(app).post("/internal/retrieve",json={"query":"procedure","top_k":5,"candidate_k":5})
    assert response.status_code==200
    body=response.json(); assert body["retrieval_metadata"]["evidence_empty"] is True
    assert body["results"]==[]
