# PolicyMesh

PolicyMesh provides banking-policy document ingestion, authorization-aware retrieval, evidence verification, citation validation, claim grounding, and local Ollama answer generation.

## Run locally

Use three PowerShell terminals.

### Retrieval service

```powershell
cd D:\credora\backend
python -m pip install -r requirements.txt
$env:APP_ENV="development"
$env:INTERNAL_SERVICE_TOKEN="local-dev-token"
python -m uvicorn app.main:app --host 127.0.0.1 --port 8001
```

Check it with:

```powershell
Invoke-RestMethod http://127.0.0.1:8001/health
```

### Answer service

Ensure Ollama is running and `qwen2.5:3b` is installed.

```powershell
cd D:\credora
$env:LLM_PROVIDER="ollama"
$env:OLLAMA_BASE_URL="http://127.0.0.1:11434"
$env:OLLAMA_MODEL="qwen2.5:3b"
$env:AUTH_MODE="firebase_or_jwt"
$env:FIREBASE_CREDENTIALS_PATH="C:\path\to\firebase-admin.json"
$env:FIREBASE_PROJECT_ID="your-firebase-project-id"
$env:RETRIEVAL_BASE_URL="http://127.0.0.1:8001"
$env:INTERNAL_SERVICE_TOKEN="local-dev-token"
$env:CORS_ORIGINS="http://localhost:3000"
python -m uvicorn policymesh.answer_engine.router:create_app --factory --host 127.0.0.1 --port 8002
```

The answer service requires a valid Firebase ID token for `POST /api/ask`. Keep Firebase Admin credentials and `INTERNAL_SERVICE_TOKEN` server-side only.

### Existing static frontend

```powershell
cd D:\credora
python -m http.server 3000 --bind 127.0.0.1
```

Open [http://localhost:3000](http://localhost:3000). The frontend calls the answer service at `http://127.0.0.1:8002`, configured by `window.credoraApiBaseUrl` in `firebase-config.js`.

## Firebase setup

Replace the `null` value in `firebase-config.js` with the public Web configuration containing `apiKey`, `authDomain`, `projectId`, and `appId`. Enable Email/Password authentication and authorize `localhost` in Firebase. The backend uses `FIREBASE_CREDENTIALS_PATH` for Firebase Admin verification and `FIREBASE_PROJECT_ID` for project binding.

If Web configuration is missing, sign-in is disabled and the frontend does not present demo content as a real authenticated answer.

## API endpoints

| Service | Endpoint | Purpose |
|---|---|---|
| Retrieval | `GET /health` | Retrieval and index health |
| Retrieval | `POST /documents/upload` | Upload and ingest a policy document |
| Retrieval | `GET /documents` | List authorized documents |
| Retrieval | `POST /internal/retrieve` | Internal service-only retrieval |
| Answer | `POST /api/ask` | Authenticated policy question answering |

The browser calls only `/api/ask`; it must never call `/internal/retrieve` directly.

Example request:

```json
{
  "question": "What income proof is needed for a home loan?",
  "answer_mode": "DETAILED",
  "top_k": 5
}
```

Responses include answer state, evidence status, confidence label, citations, quoted passages, provenance, uncertainty, and guardrail flags. States include `VERIFIED`, `UNCERTAIN`, `CONFLICT`, `UNSUPPORTED`, and `PROVIDER_ERROR`.

## Tests

```powershell
cd D:\credora
python -m pytest tests backend/tests -q
python -m backend.evaluation.evaluate_bm25
python -m policymesh.evaluation_evidence
```

The current PolicyMesh regression baseline is 62 passing tests. Native Torch, FAISS, PyMuPDF, and reranking may be unavailable when Windows application-control policy blocks native DLLs; health output reports those limitations.

## Security

- Firebase ID tokens are verified server-side.
- Retrieval uses a separate `X-Service-Token` credential.
- RBAC and temporal filtering occur before evidence reaches the answer engine.
- Citation, numeric-claim, prompt-injection, and claim-grounding checks remain enabled.
- There is no silent fallback between providers, models, or mocks.
- Never commit `.env` files, Firebase Admin JSON, API keys, or service tokens.

See [FRONTEND_INTEGRATION_GUIDE.md](FRONTEND_INTEGRATION_GUIDE.md) for the detailed frontend contract.
