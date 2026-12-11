from __future__ import annotations

import httpx
import numpy as np
import hashlib
import re

from app.config import Settings, get_settings


class EmbeddingProvider:
    """Generates dense embeddings for Qdrant indexing and retrieval.

    Supports:
    - local_svd: Stateless deterministic word + char-ngram hashed dense vectors (offline).
    - ollama: Local Ollama /api/embeddings endpoint.
    - openai_compatible: OpenAI-compatible /embeddings endpoint.
    """

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.dim = self.settings.embedding_dim

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        provider = self.settings.embedding_provider
        if provider == "ollama":
            return [self._embed_ollama(t) for t in texts]
        if provider == "openai_compatible":
            return self._embed_openai(texts)
        return self._embed_local(texts)

    def embed_query(self, text: str) -> list[float]:
        return self.embed_texts([text])[0]

    def _embed_local(self, texts: list[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        for text in texts:
            vector = np.zeros(self.dim, dtype=np.float32)
            lower = text.lower()
            words = re.findall(r"[a-zA-Z0-9_.-]+", lower)
            padded = f"  {lower}  "
            features = [("w", word) for word in words]
            features += [
                ("c", padded[i:i + n])
                for n in (3, 4, 5)
                for i in range(len(padded) - n + 1)
            ]
            for feature_type, feature in features:
                digest = hashlib.sha256(feature.encode("utf-8")).digest()
                index = int.from_bytes(digest[:4], "little") % self.dim
                weight = 1.35 if feature_type == "w" else 0.65
                sign = 1.0 if digest[4] % 2 == 0 else -1.0
                vector[index] += weight * sign
            norm = float(np.linalg.norm(vector))
            if norm > 0.0:
                vector /= norm
            vectors.append(vector.tolist())
        return vectors

    def _embed_ollama(self, text: str) -> list[float]:
        url = f"{self.settings.ollama_base_url}/api/embeddings"
        with httpx.Client(timeout=self.settings.integration_timeout_seconds) as client:
            resp = client.post(url, json={"model": self.settings.ollama_embed_model, "prompt": text})
            resp.raise_for_status()
            data = resp.json()
        vec = data.get("embedding")
        if not isinstance(vec, list) or not vec:
            raise RuntimeError("Ollama returned an empty embedding vector.")
        return self._fit_dimension([float(x) for x in vec])

    def _embed_openai(self, texts: list[str]) -> list[list[float]]:
        if not self.settings.openai_api_key:
            raise RuntimeError("OPENAI_API_KEY is required when EMBEDDING_PROVIDER=openai_compatible.")
        url = f"{self.settings.openai_base_url}/embeddings"
        headers = {"Authorization": f"Bearer {self.settings.openai_api_key}"}
        with httpx.Client(timeout=self.settings.integration_timeout_seconds) as client:
            resp = client.post(url, headers=headers, json={"model": "text-embedding-3-small", "input": texts})
            resp.raise_for_status()
            data = resp.json()
        items = sorted(data.get("data", []), key=lambda item: item.get("index", 0))
        return [self._fit_dimension([float(x) for x in item["embedding"]]) for item in items]

    def _fit_dimension(self, vector: list[float]) -> list[float]:
        if len(vector) == self.dim:
            result = vector
        elif len(vector) > self.dim:
            result = vector[: self.dim]
        else:
            result = vector + [0.0] * (self.dim - len(vector))
        norm = float(np.linalg.norm(np.asarray(result, dtype=np.float32)))
        if norm == 0.0:
            return result
        return (np.asarray(result, dtype=np.float32) / norm).tolist()
