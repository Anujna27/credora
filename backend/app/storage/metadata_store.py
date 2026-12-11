import json, os
from pathlib import Path
from ..models.document import DocumentRecord, ChunkRecord
class MetadataStore:
    def __init__(self,path: Path): self.path=path; self.documents={}; self.chunks={}; self.load()
    def load(self):
        if self.path.exists():
            data=json.loads(self.path.read_text()); self.documents={k:DocumentRecord(**v) for k,v in data.get("documents",{}).items()}; self.chunks={k:ChunkRecord(**v) for k,v in data.get("chunks",{}).items()}
    def save(self):
        tmp=self.path.with_suffix(".tmp"); tmp.write_text(json.dumps({"documents":{k:v.model_dump(mode="json") for k,v in self.documents.items()},"chunks":{k:v.model_dump(mode="json") for k,v in self.chunks.items()}},indent=2)); os.replace(tmp,self.path)
