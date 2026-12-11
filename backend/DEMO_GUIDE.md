# PolicyMesh Person 1 Demo

All files in `data/demo_documents` are synthetic demonstration documents. They are explicitly not official bank policies, RBI circulars, or regulatory advice.

## Start

```powershell
cd D:\credora\backend
python -m pip install -r requirements.txt
Copy-Item .env.example .env
uvicorn app.main:app --reload
```

If Torch, FAISS, or PyMuPDF are blocked by host policy, the service still exposes the health state and BM25 retrieval. Do not describe BM25-only output as dense retrieval.

## Upload the demo corpus

Upload the five TXT or DOCX files from `data/demo_documents` to `POST /documents/upload` with their corresponding metadata. The documents are:

- Home Loan Eligibility Policy
- Savings Account Fees and Charges
- Failed UPI Transaction Procedure
- KYC Documentation Requirements
- Customer Grievance Redressal Procedure

## Failed UPI demonstration

Call `/internal/retrieve` with:

```json
{
  "query": "What should a customer do when money is deducted but a UPI transaction fails?",
  "top_k": 5,
  "candidate_k": 20,
  "rerank": false,
  "filters": {"product": "upi"}
}
```

Inspect each returned `text`, `document_title`, `section`, `source_location`, `bm25_score`, and `rrf_score`. When native ML dependencies are available, the same response can additionally contain dense scores and an applied rerank score.

## Security demonstration

Upload an employee-only synthetic document with `access_level=employee` and `allowed_roles=employee`. Query with `X-PolicyMesh-Role: customer`; the document must not appear. Query with `X-PolicyMesh-Role: employee`; it may appear. Repeat for management and verify that employee does not receive management-only evidence.

## Unknown question

Query for a nonexistent topic such as `quantum pineapple fraud`. The expected result is HTTP 200, an empty `results` list, and `retrieval_metadata.evidence_empty=true`.

## Offline evaluation

The current host supports BM25 evaluation:

```powershell
cd D:\credora
python -m backend.evaluation.evaluate_bm25
```

The evaluation uses 15 questions, reports Recall@5 and MRR, and does not simulate embeddings or reranking.
