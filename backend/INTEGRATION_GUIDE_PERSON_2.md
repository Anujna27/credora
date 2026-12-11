# Person 2 Integration Guide

## Endpoint

`POST /internal/retrieve`

The endpoint returns evidence only. It does not generate an answer, assign answer confidence, or decide whether the evidence is sufficient for a final response.

Every request must include `X-Service-Token: <INTERNAL_SERVICE_TOKEN>`. In local development, the caller role may additionally be supplied through `X-PolicyMesh-Role`. The service token establishes trusted service identity; it does not grant document access. Replace the development role middleware with the project's authenticated user context before production use.

## Request

```json
{
  "query": "What should a customer do when money is deducted but a UPI transaction fails?",
  "top_k": 5,
  "candidate_k": 20,
  "rerank": true,
  "filters": {
    "bank": null,
    "product": "upi",
    "region": null,
    "category": "transaction_support",
    "issuing_authority": null,
    "effective_on": "2025-06-01"
  }
}
```

`top_k` is the returned result limit. `candidate_k` is the per-retriever candidate limit. Both are bounded by Pydantic validation. Filters are applied before results are exposed.

## Response

```json
{
  "query": "What should a customer do when money is deducted but a UPI transaction fails?",
  "results": [
    {
      "chunk_id": "SYN-UPI-FAIL-001:1",
      "document_id": "SYN-UPI-FAIL-001",
      "document_title": "failed_upi_transaction_procedure",
      "text": "If money was deducted but the transaction shows failed...",
      "page_start": null,
      "page_end": null,
      "section": "2.2",
      "heading": "2.2 Debit without successful credit",
      "chunk_index": 1,
      "source_location": "paragraph 8",
      "document_version": "2025.1",
      "effective_from": "2025-03-01",
      "valid_to": null,
      "issuing_authority": "Synthetic PolicyMesh Demonstration Bank",
      "category": "transaction_support",
      "access_level": "public",
      "allowed_roles": [],
      "bank": null,
      "product": "upi",
      "region": null,
      "jurisdiction": null,
      "dense_score": null,
      "bm25_score": 4.2,
      "rrf_score": 0.01639344262295082,
      "rerank_score": null
    }
  ],
  "retrieval_metadata": {
    "dense_enabled": false,
    "bm25_enabled": true,
    "hybrid_enabled": true,
    "reranking_enabled": false,
    "reranking_applied": false,
    "candidate_count": 3,
    "returned_count": 1,
    "source_document_count": 1,
    "multiple_source_documents": false,
    "evidence_empty": false,
    "conflicting_versions": false
  }
}
```

The response shape is stable, but values are examples of the schema. Person 2 must use the returned values and must not treat `dense_score`, `bm25_score`, `rrf_score`, or `rerank_score` as a confidence percentage. A null `dense_score` or `rerank_score` means that method was not applied to that result.

`page_start` and `page_end` are populated only where the source extractor has page information. DOCX and TXT use `source_location`, such as paragraph or table references, and do not receive fabricated page numbers.

## Empty evidence and errors

An unknown or filtered-out question returns HTTP 200 with `results: []` and `retrieval_metadata.evidence_empty: true`. Person 2 should use that state to implement grounded refusal behavior.

Missing or invalid service tokens return HTTP 401. If development is running without `INTERNAL_SERVICE_TOKEN`, the protected endpoint returns HTTP 503. In production, the application refuses to start without the token. Invalid JSON, empty queries, or out-of-range limits return HTTP 422. Invalid uploads return HTTP 400 or 413. Unauthorized documents are filtered before response serialization and are not included in error details.

## Python example

```python
import os
import requests

response = requests.post(
    "http://127.0.0.1:8000/internal/retrieve",
    headers={
        "X-Service-Token": os.environ["INTERNAL_SERVICE_TOKEN"],
        "X-PolicyMesh-Role": "customer",  # development role context only
    },
    json={
        "query": "What should I do if a UPI payment fails after debit?",
        "top_k": 5,
        "candidate_k": 20,
        "rerank": False,
        "filters": {"product": "upi"},
    },
    timeout=30,
)
response.raise_for_status()
evidence = response.json()
for result in evidence["results"]:
    print(result["text"], result["document_title"], result["section"])
```

Person 2 should pass the original query, source passages, provenance, and separate retrieval scores into the answer-generation prompt or grounding layer. The retrieval service must remain independent of the LLM provider.
