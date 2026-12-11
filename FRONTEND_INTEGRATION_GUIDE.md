# PolicyMesh frontend integration guide

## Local configuration

The provisional development default is local Ollama with Qwen:

```ini
LLM_PROVIDER=ollama
OLLAMA_BASE_URL=http://127.0.0.1:11434
OLLAMA_MODEL=qwen2.5:3b
```

`granite-code:8b` remains selectable by changing `OLLAMA_MODEL`. Restart the answer service after changing environment variables. There is no automatic model or provider fallback. Qwen is not production-validated.

## Start locally

From the repository root, start the existing static frontend with Python's standard library:

```powershell
python -m http.server 3000 --bind 127.0.0.1
```

Open `http://localhost:3000`. Start the answer service on port 8002 and retrieval on port 8001. The internal service token is server-to-server only and must never be placed in frontend files.

## Firebase setup

`firebase-config.js` requires the public Web app fields `apiKey`, `authDomain`, `projectId`, and `appId`. The Firebase project must have Email/Password sign-in enabled and `localhost` authorized for local development. Firebase Admin verification requires server-side `FIREBASE_CREDENTIALS_PATH` and `AUTH_MODE=firebase_or_jwt`; the service-account JSON must never be copied into the frontend or committed.

When Web configuration is missing or incomplete, the UI disables sign-in and does not offer the demo workspace as an authenticated substitute.

## Endpoints

The document service normally runs on port 8001 and the answer service on its configured port.

### `GET /health`

Returns service and index readiness, including `embedding_model_loaded`, `faiss_index_loaded`, `bm25_ready`, indexed document/chunk counts, and `reranking_available`.

### `POST /documents/upload`

Multipart form upload. Required field: `file`, `document_title`. Optional metadata fields include `category`, `issuing_authority`, `effective_from`, `valid_to`, `document_version`, `access_level`, `allowed_roles`, `bank`, `product`, `region`, and `jurisdiction`.

Example:

```bash
curl -F "file=@policy.pdf" -F "document_title=Home Loan Policy" \
  -F "access_level=customer" -F "allowed_roles=customer,employee" \
  http://localhost:8001/documents/upload
```

### `POST /internal/retrieve`

Internal service endpoint. Requires `X-Service-Token` matching the server-side `INTERNAL_SERVICE_TOKEN`. It accepts the retrieval request and returns authorized chunks with scores and provenance. Frontends should normally call `/api/ask`, not this endpoint.

### `POST /api/ask`

Request:

```json
{
  "question": "What income proof is needed for a home loan?",
  "answer_mode": "DETAILED",
  "top_k": 5,
  "filters": {}
}
```

`user_role` is not trusted for access escalation. The public orchestration path uses the authenticated server-side role; development role headers are disabled in production.

Response shape:

```json
{
  "answer": "...",
  "state": "VERIFIED",
  "evidence_status": "SUFFICIENT",
  "confidence_label": "HIGH",
  "citations": [{
    "document_id": "...",
    "document_title": "...",
    "page": 2,
    "section": "2.1",
    "chunk_id": "...",
    "quoted_passage": "...",
    "document_version": "2025.1"
  }],
  "missing_information": [],
  "conflicting_evidence": [],
  "uncertainty": null,
  "follow_up_questions": [],
  "suggested_actions": [],
  "guardrail_flags": [],
  "policy_version_notes": [],
  "answer_mode": "DETAILED"
}
```

Possible states:

- `VERIFIED`: claims passed evidence, citation, and grounding checks.
- `UNCERTAIN`: evidence is incomplete or the answer needs qualification.
- `CONFLICT`: authorized evidence or generated claims contain a conflict.
- `UNSUPPORTED`: evidence is absent, irrelevant, contradictory, or insufficient.
- `PROVIDER_ERROR`: the configured LLM failed or timed out. This is not a successful abstention.

`PARTIAL` is an `evidence_status` value, not a current `ResponseState` value.

## Frontend behavior

Display each citation as a source card using `document_title`, `document_version`, `page`, `section`, and `quoted_passage`. Treat `UNCERTAIN`, `CONFLICT`, `UNSUPPORTED`, and `PROVIDER_ERROR` as non-verified outcomes. Never display internal error text, service tokens, environment values, or raw provider responses.

Use HTTP 401 for missing/invalid service authentication, 403 for authorization failures where applicable, 404 for hidden documents, 422 for invalid request data, 413 for oversized uploads, and 500/503 for service availability failures. The answer payload remains user-safe and does not expose provider secrets.

## CORS

CORS is disabled unless explicitly configured. For local frontend development, set a comma-separated allowlist on the answer service, for example:

```ini
CORS_ORIGINS=http://localhost:3000,http://localhost:5173
```

Do not use `*` with credentialed authentication. Production origins should be explicit.

## Security contract

Authorization, temporal filtering, evidence verification, prompt-injection protection, citation validation, numeric-claim validation, and claim-level grounding occur server-side. The frontend must not attempt to reproduce or override them.
