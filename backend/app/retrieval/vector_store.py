import json, os
from pathlib import Path
import numpy as np
class VectorStore:
    def __init__(self,path: Path):
        self.path=path; self.index=None; self.ids=[]; self.error=None
        try:
            import faiss
            if path.exists(): self.index=faiss.read_index(str(path)); self.ids=json.loads(path.with_suffix(".json").read_text())
        except Exception as e: self.index=None; self.ids=[]; self.error=str(e)
    @property
    def ready(self): return self.index is not None and bool(self.ids)
    def rebuild(self, vectors: np.ndarray, ids: list[str]):
        try: import faiss
        except Exception as e: self.error=str(e); self.index=None; self.ids=[]; return False
        dim=vectors.shape[1] if len(vectors) else 1
        new=faiss.IndexFlatIP(dim)
        if len(vectors): new.add(vectors.astype("float32"))
        tmp=self.path.with_suffix(".tmp"); faiss.write_index(new,str(tmp)); os.replace(tmp,self.path)
        self.path.with_suffix(".tmp.json").write_text(json.dumps(ids)); os.replace(self.path.with_suffix(".tmp.json"),self.path.with_suffix(".json"))
        self.index=new; self.ids=ids
        self.error=None
        return True
    def search(self, vector: np.ndarray, k: int):
        if not self.ready: return []
        scores, pos=self.index.search(vector.astype("float32"),min(k,len(self.ids)))
        return [(self.ids[i],float(scores[0][j])) for j,i in enumerate(pos[0]) if i >= 0]
