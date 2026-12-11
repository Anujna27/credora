"""Evaluate the working BM25 path over the synthetic banking corpus."""
import json
from pathlib import Path
from backend.app.ingestion.file_validator import extract
from backend.app.ingestion.chunker import chunk_segments
from backend.app.models.document import DocumentMetadata
from backend.app.retrieval.bm25_store import BM25Store

ROOT = Path(__file__).parents[1]
DOCS = {
    "home_loan_eligibility_policy.txt": "SYN-HOME-LOAN-001",
    "savings_account_fees.txt": "SYN-SAVINGS-FEES-001",
    "failed_upi_transaction_procedure.txt": "SYN-UPI-FAIL-001",
    "kyc_documentation_requirements.txt": "SYN-KYC-001",
    "customer_grievance_redressal_procedure.txt": "SYN-GRIEVANCE-001",
}

def build_chunks():
    chunks=[]
    for filename, document_id in DOCS.items():
        path=ROOT / "data" / "demo_documents" / filename
        segments=extract("txt",path.read_bytes())
        metadata=DocumentMetadata(document_title=filename.removesuffix(".txt"),document_version="2025.1",access_level="public",allowed_roles=[])
        chunks.extend(chunk_segments(document_id,segments,metadata,700,120))
    return chunks

def main():
    chunks=build_chunks(); store=BM25Store(); store.rebuild(chunks)
    questions=json.loads((Path(__file__).parent / "questions.json").read_text(encoding="utf-8")); hits=0; reciprocal_sum=0.0; rows=[]
    by_id={c.chunk_id:c for c in chunks}
    for item in questions:
        results=store.search(item["question"],5); ranked=[by_id[cid] for cid,_ in results]; expected=item["expected_document"]; rank=next((i+1 for i,c in enumerate(ranked) if c.document_id==expected),None)
        if rank: hits+=1; reciprocal_sum+=1/rank
        rows.append({"question":item["question"],"expected_document":expected,"rank":rank,"top_chunks":[c.chunk_id for c in ranked],"top_titles":[c.document_title for c in ranked]})
    print(json.dumps({"retriever":"BM25","question_count":len(questions),"recall_at_5":hits/len(questions),"mrr":reciprocal_sum/len(questions),"relevant_in_top_5":hits,"rows":rows},indent=2))

if __name__ == "__main__": main()
