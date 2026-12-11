import logging
import numpy as np
log=logging.getLogger(__name__)
class EmbeddingService:
    def __init__(self, model_name: str):
        self.model_name=model_name; self.model=None; self.error=None
        try:
            from sentence_transformers import SentenceTransformer
            self.model=SentenceTransformer(model_name)
        except Exception as e:
            self.error=str(e); log.warning("Embedding model unavailable: %s", e)
    @property
    def available(self): return self.model is not None
    def encode(self, texts: list[str]) -> np.ndarray:
        if not texts: return np.empty((0,0),dtype="float32")
        if not self.model: raise RuntimeError(f"Embedding model unavailable: {self.error}")
        return np.asarray(self.model.encode(texts,normalize_embeddings=True,show_progress_bar=False),dtype="float32")
