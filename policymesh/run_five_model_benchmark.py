"""Five-case sequential live comparison runner."""
from __future__ import annotations
import json, time
from pathlib import Path
from fastapi.testclient import TestClient
from backend.app.retrieval.bm25_store import BM25Store
from policymesh.answer_engine.config import AnswerEngineConfig
from policymesh.answer_engine.router import create_app
from policymesh.answer_engine.retrieval_client import RetrievalResult
from policymesh.answer_engine.schemas import RetrievedChunk
from policymesh.answer_engine.engine import AnswerEngine

QUESTIONS = [
    ("income", "What income proof is needed for a home loan?"),
    ("numeric", "What balance threshold applies to the savings account maintenance charge?"),
    ("procedure", "What should a customer do when a UPI transaction fails after money is deducted?"),
    ("unsupported", "What is the exact home loan approval turnaround time?"),
    ("complex", "What documents are required to apply for a home loan?"),
]

class CorpusRetrievalClient:
    def __init__(self, chunks):
        self._by = {c.chunk_id: c for c in chunks}
        self._store = BM25Store(); self._store.rebuild(chunks)
    def retrieve(self, query: str, user_role: str = "customer", top_k: int = 5, filters=None):
        rows = []
        for cid, raw in self._store.search(query, top_k):
            c = self._by[cid]
            rows.append(RetrievedChunk(chunk_id=c.chunk_id, document_id=c.document_id,
                document_title=c.document_title, text=c.text, section=c.section,
                retrieval_score=min(raw/(raw+1), .99) if raw > 0 else 0.0,
                is_authorized=True, document_version=c.document_version))
        return RetrievalResult(chunks=rows)

def main():
    from backend.evaluation.evaluate_bm25 import build_chunks
    chunks = build_chunks()
    cfg = AnswerEngineConfig.from_env()
    engine = AnswerEngine(config=cfg, retrieval_client=CorpusRetrievalClient(chunks))
    client = TestClient(create_app(engine)); results = []
    for label, question in QUESTIONS:
        started = time.perf_counter()
        try:
            response = client.post('/api/ask', json={'question': question})
            body = response.json(); latency = (time.perf_counter()-started)*1000
            results.append({'label': label, 'question': question, 'http_status': response.status_code,
                'state': body.get('state'), 'answer': body.get('answer'),
                'citations': body.get('citations', []), 'flags': body.get('guardrail_flags', []),
                'latency_ms': round(latency, 1),
                'provider_error': 'LLM_SERVICE_ERROR' in body.get('guardrail_flags', [])})
        except Exception as exc:
            results.append({'label': label, 'question': question, 'http_status': None,
                'state': None, 'answer': None, 'citations': [], 'flags': [],
                'latency_ms': round((time.perf_counter()-started)*1000, 1),
                'provider_error': True, 'error': type(exc).__name__})
    out = {'provider': cfg.llm_provider, 'model': cfg.ollama_model,
           'question_count': len(results), 'provider_failures': sum(r['provider_error'] for r in results),
           'results': results}
    Path('policymesh/granite_five_results.json').write_text(json.dumps(out, indent=2), encoding='utf-8')
    print(json.dumps(out, indent=2))
if __name__ == '__main__': main()
