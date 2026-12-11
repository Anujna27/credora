# PolicyMesh RAG & Document Intelligence

This module owns extraction, provenance-preserving chunking, embeddings, FAISS, BM25, RRF hybrid retrieval, optional cross-encoder reranking, metadata filtering, access control, and incremental ingestion. It does not generate answers.

## Run

```powershell
cd backend
python -m pip install -r requirements.txt
Copy-Item .env.example .env
uvicorn app.main:app --reload
```

Models are local Sentence Transformers models. The first run may download `sentence-transformers/all-MiniLM-L6-v2` and, when enabled, `cross-encoder/ms-marco-MiniLM-L-6-v2`. Health reports actual model availability; BM25 remains available independently.

## Person 2 contract

Call `POST /internal/retrieve` with JSON `{ "query": "...", "top_k": 5, "candidate_k": 20, "rerank": true, "filters": {"product":"home_loan"} }`. In development, supply the caller role through `X-PolicyMesh-Role`; production must replace this middleware with real authentication. Results contain exact source text, chunk/document IDs, page/section/location provenance, validity metadata, dense/BM25/RRF/rerank scores, and evidence metadata. Other endpoints are `POST /documents/upload`, `GET /documents`, `GET /documents/{document_id}`, and `GET /health`.

Upload metadata fields mirror `DocumentMetadata`; `allowed_roles` is a comma-separated form field. Demo/test content is synthetic and is not an official bank circular or regulation.

## Current host limitation

This host is 64-bit Windows Python 3.14.7. Torch 2.15.0, PyMuPDF 1.28.2, and FAISS CPU 1.16.1 are installed, but Windows application control rejects their native DLLs with WinError 4551 (`torch_python.dll`, `_mupdf`, and `_swigfaiss`). The application does not bypass that policy or claim dense/PDF readiness. Health exposes `embedding_model_loaded`, `faiss_index_loaded`, and `faiss_error`; ingestion remains safe and BM25 remains usable when native components are blocked.

For a full native setup, use an isolated Python 3.11 or 3.12 x64 environment on a machine where the organization permits these native package DLLs, then install `requirements.txt`. No alternate Python interpreter is installed on the current host, so a compatible isolated installation could not be tested here.

Run tests with `python -m pytest backend/tests -q`.

## Internal service authentication

Set `INTERNAL_SERVICE_TOKEN` in the local environment or `.env` file before calling `POST /internal/retrieve`. The value is a shared service secret and must not be committed, logged, exposed to a browser, or placed in request JSON. Send it as `X-Service-Token`. Missing or invalid tokens return HTTP 401; an unconfigured development server returns HTTP 503; production startup fails if the setting is missing.
