import httpx
import pytest

from policymesh.answer_engine.config import AnswerEngineConfig
from policymesh.answer_engine.llm_client import LLMError, LLMTimeoutError, OllamaLLMClient, create_llm_client

class FakeClient:
    def __init__(self, response=None, error=None): self.response=response; self.error=error; self.request=None
    def __enter__(self): return self
    def __exit__(self,*args): return False
    def post(self, url, json):
        self.request=(url,json)
        if self.error: raise self.error
        return self.response

def response(payload, status=200):
    return httpx.Response(status,json=payload,request=httpx.Request("POST","http://localhost:11434/api/chat"))

def test_ollama_request_and_structured_response(monkeypatch):
    fake=FakeClient(response({"message":{"role":"assistant","content":'{"answer": "ok"}'}}))
    monkeypatch.setattr(httpx,"Client",lambda timeout: fake)
    client=OllamaLLMClient(AnswerEngineConfig(ollama_model="granite-code:8b"))
    assert client.generate_json("system","user")=={"answer":"ok"}
    url,payload=fake.request
    assert url.endswith("/api/chat") and payload["model"]=="granite-code:8b"
    assert payload["stream"] is False and payload["format"]=="json"
    assert payload["messages"][0]["role"]=="system"

@pytest.mark.parametrize("content", ["", "not json", "[]"])
def test_ollama_malformed_or_empty_response(monkeypatch, content):
    fake=FakeClient(response({"message":{"content":content}})); monkeypatch.setattr(httpx,"Client",lambda timeout: fake)
    with pytest.raises(LLMError): OllamaLLMClient(AnswerEngineConfig()).generate_json("s","u")

def test_ollama_unavailable_and_timeout(monkeypatch):
    for error,expected in [(httpx.ConnectError("offline"),LLMError),(httpx.ReadTimeout("slow"),LLMTimeoutError)]:
        fake=FakeClient(error=error); monkeypatch.setattr(httpx,"Client",lambda timeout: fake)
        with pytest.raises(expected): OllamaLLMClient(AnswerEngineConfig()).generate_json("s","u")

def test_ollama_model_unavailable(monkeypatch):
    fake=FakeClient(response(response({"error":"model not found"},404).json(),404)); monkeypatch.setattr(httpx,"Client",lambda timeout: fake)
    with pytest.raises(LLMError,match="model is unavailable"): OllamaLLMClient(AnswerEngineConfig()).generate_json("s","u")

def test_provider_selection_has_no_fallback(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER","ollama"); monkeypatch.setenv("OLLAMA_MODEL","granite-code:8b")
    assert isinstance(create_llm_client(AnswerEngineConfig.from_env()),OllamaLLMClient)
    with pytest.raises(LLMError,match="Unsupported LLM_PROVIDER"):
        create_llm_client(AnswerEngineConfig(llm_provider="unknown"))
