"""Grounded answer synthesis for institutional RAG responses."""

from __future__ import annotations

import anthropic
import httpx

from app.config import Settings
from app.schemas import Citation, RuleEvaluationTrace


def build_context(citations: list[Citation], rules: list[RuleEvaluationTrace]) -> str:
    parts = []
    for citation in citations:
        parts.append(
            f"[{citation.chunk_id}] {citation.document_title}, page {citation.page_number}, "
            f"section {citation.section}: {citation.snippet}"
        )
    for trace in rules:
        parts.append(
            f"[rule:{trace.rule_id}] {trace.title}: {trace.effect_summary or trace.status}"
        )
    return "\n".join(parts)


def generate_answer(
    query: str,
    citations: list[Citation],
    rules: list[RuleEvaluationTrace],
    settings: Settings,
    abstained: bool,
) -> str:
    if abstained:
        return "I cannot answer this reliably because the authorized evidence is insufficient or conflicting."

    context = build_context(citations, rules)
    if settings.llm_provider == "anthropic":
        if not settings.anthropic_api_key:
            raise RuntimeError("ANTHROPIC_API_KEY is required for the anthropic provider.")
        client = anthropic.Anthropic(api_key=settings.anthropic_api_key)
        message = client.messages.create(
            model=settings.anthropic_model,
            max_tokens=500,
            system="Answer only from the supplied institutional evidence. Cite chunk IDs and rule IDs. Never invent policy.",
            messages=[{"role": "user", "content": f"Evidence:\n{context}\n\nQuestion:\n{query}"}],
        )
        return "".join(block.text for block in message.content if getattr(block, "text", None)).strip()

    if settings.llm_provider == "ollama":
        url = f"{settings.ollama_base_url}/api/generate"
        payload = {
            "model": settings.ollama_model,
            "prompt": (
                "Answer only from the evidence below. Cite chunk IDs and rule IDs. "
                f"Evidence:\n{context}\n\nQuestion:\n{query}"
            ),
            "stream": False,
        }
        with httpx.Client(timeout=settings.integration_timeout_seconds) as client:
            response = client.post(url, json=payload)
            response.raise_for_status()
            return str(response.json().get("response", "")).strip()

    if settings.llm_provider == "openai_compatible":
        if not settings.openai_api_key:
            raise RuntimeError("OPENAI_API_KEY is required for the openai_compatible provider.")
        headers = {"Authorization": f"Bearer {settings.openai_api_key}"}
        payload = {
            "model": settings.openai_model,
            "messages": [
                {"role": "system", "content": "Answer only from supplied institutional evidence. Cite chunk IDs and rule IDs."},
                {"role": "user", "content": f"Evidence:\n{context}\n\nQuestion:\n{query}"},
            ],
            "temperature": 0.1,
        }
        with httpx.Client(timeout=settings.integration_timeout_seconds) as client:
            response = client.post(
                f"{settings.openai_base_url}/chat/completions",
                headers=headers,
                json=payload,
            )
            response.raise_for_status()
            return str(response.json()["choices"][0]["message"]["content"]).strip()

    # Fully offline deterministic synthesis; designed for hackathon demos and tests.
    sentences = []
    if rules:
        for trace in rules[:3]:
            if trace.status == "PASSED":
                sentences.append(
                    f"{trace.title}: {trace.effect_summary or 'the rule passed'} "
                    f"(rule {trace.rule_id}, {trace.document_title}, page {trace.page_number})."
                )
            elif trace.status == "MISSING_INPUTS":
                sentences.append(
                    f"{trace.title} requires missing fact(s): {', '.join(trace.missing_inputs)} "
                    f"(rule {trace.rule_id})."
                )
    if citations:
        citation = citations[0]
        sentences.append(
            f"Relevant evidence: {citation.snippet} "
            f"[source: {citation.document_title}, page {citation.page_number}, section {citation.section}]."
        )
    return " ".join(sentences) or "No sufficient authorized evidence is available."
