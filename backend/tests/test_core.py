from backend.app.ingestion.txt_extractor import extract_txt
from backend.app.ingestion.chunker import chunk_segments
from backend.app.models.document import DocumentMetadata, ChunkRecord
from backend.app.retrieval.metadata_filter import authorized
def test_txt_and_chunking():
    seg=extract_txt(b"1 Eligibility\n\nApplicants must be 18 or older.\n\nIncome proof is required.")
    chunks=chunk_segments("doc_1",seg,DocumentMetadata(document_title="Demo"),30,5)
    assert chunks and all(c.text for c in chunks)
def test_access_rules():
    c=ChunkRecord(chunk_id="x",document_id="d",text="secret",chunk_index=0,document_title="Internal",access_level="employee",allowed_roles=["employee"])
    assert authorized(c,"customer") is False
    assert authorized(c,"employee") is True
def test_bm25():
    from backend.app.retrieval.bm25_store import BM25Store
    from types import SimpleNamespace
    b=BM25Store(); b.rebuild([SimpleNamespace(chunk_id="a",text="home loan eligibility"),SimpleNamespace(chunk_id="b",text="savings fees")])
    assert b.search("home loan",2)[0][0]=="a"
