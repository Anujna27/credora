import logging
log=logging.getLogger(__name__)
class Reranker:
    def __init__(self, model_name: str, enabled: bool):
        self.enabled=enabled; self.model=None; self.error=None
        if not enabled: return
        try:
            from sentence_transformers import CrossEncoder
            self.model=CrossEncoder(model_name)
        except Exception as e:
            self.error=str(e); log.warning("Reranker unavailable: %s", e)
    @property
    def available(self): return self.model is not None
    def score(self, query: str, texts: list[str]) -> list[float]:
        if not self.model: raise RuntimeError(f"Reranker unavailable: {self.error}")
        return [float(x) for x in self.model.predict([(query,t) for t in texts])]
