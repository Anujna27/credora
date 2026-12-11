"""Live Ollama answer-engine evaluation over the synthetic BM25 corpus."""
from __future__ import annotations
import json, time
from pathlib import Path
from typing import Any
from fastapi.testclient import TestClient
from backend.app.retrieval.bm25_store import BM25Store
from policymesh.answer_engine.config import AnswerEngineConfig
from policymesh.answer_engine.router import create_app
from policymesh.answer_engine.retrieval_client import RetrievalResult
from policymesh.answer_engine.schemas import RetrievedChunk

QUESTIONS = [
    ("supported", "What documents are required to apply for a home loan?"),
    ("supported", "What income proof is needed for a home loan?"),
    ("numeric", "What balance threshold applies to the savings account maintenance charge?"),
    ("supported", "What should a customer do when a UPI transaction fails after money is deducted?"),
    ("supported", "Which documents are examples of KYC identity proof?"),
    ("supported", "How can a customer raise and escalate a complaint?"),
    ("partial", "What is the exact home loan approval turnaround time?"),
    ("multi_document", "What documents and fees apply to a home loan?"),
    ("contradictory", "Is the savings account minimum balance fee waived?"),
    ("unsupported", "What is the policy for cryptocurrency margin trading?"),
]

class CorpusRetrievalClient:
    def __init__(self, chunks):
        self._by={c.chunk_id:c for c in chunks}; self._store=BM25Store(); self._store.rebuild(chunks)
    def retrieve(self, query: str, user_role: str="customer", top_k: int=5, filters: dict[str,Any]|None=None):
        rows=[]
        for cid, raw in self._store.search(query, top_k):
            c=self._by[cid]
            rows.append(RetrievedChunk(chunk_id=c.chunk_id,document_id=c.document_id,document_title=c.document_title,text=c.text,section=c.section,retrieval_score=min(raw/(raw+1),.99) if raw>0 else 0.0,is_authorized=True,document_version=c.document_version))
        return RetrievalResult(chunks=rows)

def build_chunks():
    from backend.evaluation.evaluate_bm25 import build_chunks as build
    return build()

def main():
    chunks=build_chunks(); engine_config=AnswerEngineConfig.from_env(); engine=__import__('policymesh.answer_engine.engine',fromlist=['AnswerEngine']).AnswerEngine(config=engine_config,retrieval_client=CorpusRetrievalClient(chunks)); client=TestClient(create_app(engine)); results=[]
    for label,question in QUESTIONS:
        started=time.perf_counter()
        try:
            response=client.post('/api/ask',json={'question':question})
            latency=round((time.perf_counter()-started)*1000,1); body=response.json(); results.append({'label':label,'question':question,'http_status':response.status_code,'state':body.get('state'),'answer':body.get('answer'),'citations':body.get('citations',[]),'guardrail_flags':body.get('guardrail_flags',[]),'latency_ms':latency,'provider_error':'LLM_SERVICE_ERROR' in body.get('guardrail_flags',[])})
        except Exception as exc:
            results.append({'label':label,'question':question,'http_status':None,'state':None,'answer':None,'citations':[],'guardrail_flags':[],'latency_ms':round((time.perf_counter()-started)*1000,1),'provider_error':True,'error_type':type(exc).__name__,'error':str(exc)})
    out={'provider':engine_config.llm_provider,'model':engine_config.ollama_model,'question_count':len(results),'successful_http':sum(x['http_status']==200 for x in results),'provider_failures':sum(x['provider_error'] for x in results),'results':results}
    path=Path(__file__).with_name('ollama_live_results.json'); path.write_text(json.dumps(out,indent=2,ensure_ascii=False),encoding='utf-8'); print(json.dumps(out,indent=2,ensure_ascii=False))
if __name__=='__main__': main()
