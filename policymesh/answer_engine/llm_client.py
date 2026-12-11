"""Explicit Ollama/Gemini clients with safe structured-JSON parsing."""

from __future__ import annotations

import json
import logging
import re
from typing import Any, Protocol

import httpx

from .config import AnswerEngineConfig

logger = logging.getLogger(__name__)


class LLMError(RuntimeError):
    """Raised when the LLM provider fails or returns unusable output."""


class LLMTimeoutError(LLMError):
    """Raised when the LLM request times out."""


class LLMClient(Protocol):
    """Protocol for LLM clients (enables deterministic mocking in tests)."""

    def generate_json(self, system_prompt: str, user_prompt: str) -> dict[str, Any]:
        """Generate a structured JSON response from system and user prompts."""
        ...


def _extract_json_object(raw_text: str) -> dict[str, Any]:
    """Safely parse a JSON object from raw model output, stripping markdown fences."""
    if not raw_text or not raw_text.strip():
        raise LLMError("Model returned an empty response.")

    cleaned = raw_text.strip()
    # Strip optional ```json ... ``` fences
    fence_match = re.match(r"^```(?:json)?\s*(.*?)\s*```$", cleaned, flags=re.DOTALL)
    if fence_match:
        cleaned = fence_match.group(1).strip()

    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise LLMError(f"Model returned malformed JSON: {exc}") from exc

    if not isinstance(parsed, dict):
        raise LLMError("Model JSON output must be a JSON object.")

    return parsed


class GeminiLLMClient:
    """HTTP client for Google Gemini generateContent API."""

    def __init__(self, config: AnswerEngineConfig) -> None:
        self._config = config

    def generate_json(self, system_prompt: str, user_prompt: str) -> dict[str, Any]:
        """Call Gemini API and return parsed JSON. Never logs API keys."""
        if not self._config.gemini_api_key:
            raise LLMError("GEMINI_API_KEY is not configured.")

        url = (
            f"{self._config.gemini_base_url.rstrip('/')}"
            f"/models/{self._config.gemini_model}:generateContent"
        )
        payload = {
            "system_instruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": {
                "temperature": self._config.temperature,
                "maxOutputTokens": self._config.max_output_tokens,
                "responseMimeType": "application/json",
            },
        }
        headers = {
            "Content-Type": "application/json",
            "x-goog-api-key": self._config.gemini_api_key,
        }

        try:
            with httpx.Client(timeout=self._config.timeout_seconds) as client:
                response = client.post(url, json=payload, headers=headers)
        except httpx.TimeoutException as exc:
            logger.warning("Gemini API request timed out after %.1fs", self._config.timeout_seconds)
            raise LLMTimeoutError("Gemini API request timed out.") from exc
        except httpx.HTTPError as exc:
            logger.warning("Gemini API HTTP error: %s", type(exc).__name__)
            raise LLMError(f"Gemini API transport error: {type(exc).__name__}") from exc

        if response.status_code >= 400:
            logger.warning("Gemini API returned status %d", response.status_code)
            raise LLMError(f"Gemini API error (HTTP {response.status_code}).")

        try:
            data = response.json()
        except ValueError as exc:
            raise LLMError("Gemini API returned non-JSON HTTP body.") from exc

        candidates = data.get("candidates")
        if not isinstance(candidates, list) or not candidates:
            raise LLMError("Gemini API response contained no candidates.")

        parts = candidates[0].get("content", {}).get("parts", [])
        if not isinstance(parts, list) or not parts:
            raise LLMError("Gemini API candidate contained no content parts.")

        text = parts[0].get("text", "")
        return _extract_json_object(text)


class OllamaLLMClient:
    """Local Ollama /api/chat client with strict structured-JSON handling."""

    def __init__(self, config: AnswerEngineConfig) -> None:
        self._config = config

    def generate_json(self, system_prompt: str, user_prompt: str) -> dict[str, Any]:
        payload = {
            "model": self._config.ollama_model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "stream": False,
            "format": "json",
            "options": {
                "temperature": self._config.temperature,
                "num_predict": self._config.max_output_tokens,
            },
        }
        url = f"{self._config.ollama_base_url.rstrip('/')}/api/chat"
        try:
            with httpx.Client(timeout=self._config.timeout_seconds) as client:
                response = client.post(url, json=payload)
        except httpx.TimeoutException as exc:
            logger.warning("Ollama request timed out after %.1fs", self._config.timeout_seconds)
            raise LLMTimeoutError("Ollama request timed out.") from exc
        except httpx.HTTPError as exc:
            logger.warning("Ollama transport error: %s", type(exc).__name__)
            raise LLMError(f"Ollama transport error: {type(exc).__name__}") from exc

        if response.status_code == 404:
            raise LLMError(f"Ollama model is unavailable: {self._config.ollama_model}.")
        if response.status_code >= 400:
            logger.warning("Ollama returned status %d", response.status_code)
            raise LLMError(f"Ollama API error (HTTP {response.status_code}).")
        try:
            data = response.json()
        except ValueError as exc:
            raise LLMError("Ollama returned a non-JSON HTTP body.") from exc
        message = data.get("message") if isinstance(data, dict) else None
        content = message.get("content") if isinstance(message, dict) else None
        if not isinstance(content, str) or not content.strip():
            raise LLMError("Ollama returned an empty response.")
        return _extract_json_object(content)


def create_llm_client(config: AnswerEngineConfig) -> LLMClient:
    """Select exactly the configured provider; never silently fall back."""
    if config.llm_provider == "ollama":
        return OllamaLLMClient(config)
    if config.llm_provider == "gemini":
        return GeminiLLMClient(config)
    raise LLMError(f"Unsupported LLM_PROVIDER: {config.llm_provider}")
