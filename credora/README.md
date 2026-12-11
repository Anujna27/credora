# PolicyMesh - Person 3 Automation & Decision Support

Person 3 adds customer-facing automation on top of the existing PolicyMesh RAG backend. The module does not replace retrieval or policy generation. It converts supplied RAG answers and policy citations into safe actions, drafts, checklists, eligibility guidance, and hypothetical loan simulations.

## Implemented

- Action suggestions based on the customer query and supplied RAG context
- Loan, account-opening, KYC, and banking-service checklist generation
- Editable failed-UPI complaint, grievance, escalation, loan, and account-service drafts
- Missing UPI information detection and draft review state
- Loan criterion evaluation with `SATISFIED`, `MISSING`, `NOT MET`, and `NOT ASSESSED`
- What-if loan simulation with EMI only when an authoritative annual interest rate is supplied
- Explicit customer confirmation before copy actions
- Responsive banking dashboard
- Existing HST/PolicyMesh RAG, retrieval, verification, authentication, ingestion, and audit APIs preserved

## Backend architecture

- `app/main.py`: FastAPI application and API routes
- `app/policymesh.py`: Person 3 action, checklist, draft, eligibility, and simulation logic
- `app/schemas.py`: Pydantic request and response contracts
- `app/retrieval/`: existing dense/sparse retrieval integration
- `app/reasoning/`: existing Z3 and conformal verification
- `app/static/`: frontend HTML, CSS, and JavaScript

The repository also contains the existing `backend` (Person 1) and `policymesh/answer_engine` (Person 2) services. This integrated application is kept under `credora/` so it can be developed and tested alongside those services without overwriting their existing layouts.

The API uses supplied RAG answers and `rag_context` only. It accepts Person 2's `AnswerResponse` citation names (`document_title`, `page`, `quoted_passage`) and preserves source references. It does not invent authoritative policy criteria or interest rates. Without citations or policy criteria, it explicitly marks results as unavailable or not assessed.

## Required APIs

### POST /internal/actions/suggest

Request:

```json
{
  "query": "My money was deducted, but the receiver hasn't received it.",
  "rag_answer": "The supplied documented dispute procedure...",
  "rag_context": {
    "answer": "The supplied documented dispute procedure...",
    "citations": [],
    "policy_criteria": [],
    "retrieved": true
  }
}
```

### POST /internal/actions/draft

Request:

```json
{
  "draft_type": "upi_complaint",
  "details": {
    "transaction_date": "2026-12-10",
    "transaction_reference": "UPI123",
    "amount": 1250.50,
    "receiver_details": "Receiver name or UPI ID",
    "bank_name": "Optional bank name"
  },
  "edited_content": null,
  "customer_confirmed": false
}
```

Supported draft types:

- `upi_complaint`
- `bank_grievance_email`
- `escalation_email`
- `loan_enquiry_email`
- `account_service_request`

### POST /internal/loan/checklist

Request:

```json
{
  "checklist_type": "loan_application",
  "customer_request": "What documents do I need?",
  "rag_context": null,
  "completed_documents": []
}
```

Supported types:

- `loan_application`
- `account_opening`
- `kyc`
- `banking_service`

### POST /api/decision-support/loan/eligibility

Customer-authenticated additional guidance endpoint. Request:

```json
{
  "monthly_income": 60000,
  "employment_type": "salaried",
  "existing_obligations": 5000,
  "requested_loan_amount": 500000,
  "loan_tenure_months": 36,
  "rag_context": {
    "answer": "Documented loan criteria",
    "citations": [],
    "policy_criteria": [],
    "retrieved": true
  }
}
```

### POST /internal/loan/simulate

Request:

```json
{
  "baseline": {
    "monthly_income": 50000,
    "existing_obligations": 5000,
    "requested_loan_amount": 300000,
    "loan_tenure_months": 36
  },
  "modified": {
    "monthly_income": 70000,
    "existing_obligations": 3000,
    "requested_loan_amount": 200000,
    "loan_tenure_months": 24
  },
  "annual_interest_rate": 10,
  "annual_interest_rate_source": {
    "title": "Official loan policy",
    "page_number": 12,
    "section": "Interest rate",
    "source_uri": "https://bank.example/policy"
  }
}
```

`annual_interest_rate` must come from an authoritative source, with its citation supplied as `annual_interest_rate_source`. The service will not return an EMI if either the rate or its citation is missing.

All `/internal/...` routes require `X-Service-Token`, matching Person 1's internal retrieval boundary. The separate `/api/decision-support/...` customer routes require a valid Bearer token and are the routes used by the dashboard. `/api/decision-support/loan/eligibility` is provided in addition to the four required routes.

## RAG integration contract

Person 4 should orchestrate the teammate services in order:

1. Call Person 1's `POST /internal/retrieve` with the configured `X-Service-Token` and authorized customer context.
2. Pass the retrieved chunks to Person 2's `POST /internal/answer` as `retrieved_chunks`.
3. Pass the complete Person 2 `AnswerResponse` object as `rag_context` to a Person 3 action/checklist/draft/eligibility request.

The Person 2 response is accepted directly. Its `suggested_actions`, confidence/evidence status, missing information, guardrail flags, and citations are retained when relevant.

When Person 2 is not used, the module accepts this normalized context:

- `answer`: retrieved policy answer
- `citations`: document title, page, section, snippet, and optional source URI
- `policy_criteria`: structured criteria from authoritative policy extraction
- `retrieved`: whether retrieval succeeded
- `limitations`: any retrieval or policy limitations

For structured loan criteria, use:

```json
{
  "name": "Minimum monthly income",
  "field": "monthly_income",
  "operator": ">=",
  "value": 50000,
  "explanation": "The criterion supplied by the authoritative policy",
  "source": {
    "title": "Loan Policy",
    "page_number": 4,
    "section": "Eligibility"
  }
}
```

If the RAG module is unavailable, supply `rag_context` with `retrieved: false`, `answer: ""`, and a limitation string. The module will clearly report the unavailable evidence.

## Installation

```powershell
cd credora
.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item env.example .env
.venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8003 --reload
```

Open:

- Dashboard: `http://localhost:8003/`
- Swagger: `http://localhost:8003/docs`

## Environment

Use `.env` for local and deployment configuration. Never commit secrets.

Important variables include:

- `APP_ENV`
- `DATABASE_URL`
- `QDRANT_URL`, `QDRANT_LOCAL_PATH`, `QDRANT_COLLECTION`
- `EMBEDDING_PROVIDER`, `LLM_PROVIDER`
- `ANTHROPIC_API_KEY`, `OPENAI_API_KEY`
- `AUTH_MODE`, `JWT_SECRET`, `FIREBASE_CREDENTIALS_PATH`
- `INTERNAL_SERVICE_TOKEN`
- `PERSON1_API_URL`, `PERSON2_API_URL`
- `CONFORMAL_ALPHA`, `MIN_RETRIEVAL_SCORE`

The dashboard uses Bearer-authenticated customer routes. In development, it obtains a short-lived demo customer token from `/api/auth/token`; this endpoint is disabled in production. In production, the host frontend must provide its signed customer token in the dashboard's access-token field. Internal service calls require `INTERNAL_SERVICE_TOKEN`; never place this service secret in browser code.

## Customer approval

Generated drafts are:

- editable
- marked `review_required: true`
- marked `confirmed: false`
- never submitted automatically

The UI requires an explicit checkbox before copy/preview confirmation. No external submission endpoint is provided.

## Testing

```powershell
.venv\Scripts\python.exe -m pytest -q tests/test_person3.py
```

For a clean local run, stop any Credora Uvicorn reload process first. The local
Qdrant backend locks `data/qdrant`, so a second app process causes collection
to fail with an `AlreadyLocked` error. The reasoning and calibration tests can
run independently with:

```powershell
.venv\Scripts\python.exe -m pytest -q tests/test_reasoning_and_calibration.py
```

Current tests cover:

- UPI action suggestion and draft generation
- Missing UPI information
- Document checklist fallback and not-assessed labels
- Documented loan criterion evaluation
- What-if loan EMI and condition changes
- Static dashboard serving
- Existing health and verifier behavior

## Remaining limitations

- The repository has no existing frontend framework, so a lightweight static dashboard was added.
- Policy criterion and interest-rate accuracy depends on authoritative data supplied by Persons 1 and 2.
- Checklist fallback items are intentionally marked `NOT ASSESSED` unless supplied policy data identifies them.
- No complaint, application, email, or external bank service is submitted automatically.
