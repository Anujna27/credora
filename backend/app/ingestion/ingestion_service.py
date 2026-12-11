import uuid
from pathlib import Path
from ..models.document import DocumentMetadata, DocumentRecord
from .file_validator import file_kind, content_hash, extract
from .chunker import chunk_segments
class IngestionService:
    def __init__(self, settings, metadata, indexes):
        self.settings=settings; self.metadata=metadata; self.indexes=indexes
        self.settings.data_dir.mkdir(parents=True, exist_ok=True)
        self.settings.upload_dir.mkdir(parents=True, exist_ok=True)
        self.settings.index_dir.mkdir(parents=True, exist_ok=True)
    def ingest(self, filename: str, content: bytes, metadata: DocumentMetadata):
        kind=file_kind(filename,content); digest=content_hash(content); duplicate=next((d for d in self.metadata.documents.values() if d.file_hash==digest),None)
        if duplicate: return duplicate, True
        chunks=chunk_segments(doc_id:=f"doc_{uuid.uuid4().hex}",extract(kind,content),metadata,self.settings.chunk_size,self.settings.chunk_overlap)
        if not chunks: raise ValueError("No usable text was extracted")
        safe_name=Path(filename).name; (self.settings.upload_dir/f"{doc_id}_{safe_name}").write_bytes(content)
        doc=DocumentRecord(**metadata.model_dump(),document_id=doc_id,filename=safe_name,file_hash=digest,chunk_count=len(chunks)); self.metadata.documents[doc_id]=doc; self.metadata.chunks.update({c.chunk_id:c for c in chunks}); self.metadata.save(); self.indexes.rebuild(); return doc,False
