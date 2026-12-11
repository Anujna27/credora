from datetime import date
from pydantic import BaseModel, Field, field_validator
ACCESS_LEVELS = {"public", "customer", "employee", "management", "auditor"}
class DocumentMetadata(BaseModel):
    document_title: str = Field(min_length=1, max_length=300)
    category: str | None = None
    issuing_authority: str | None = None
    effective_from: date | None = None
    valid_to: date | None = None
    document_version: str | None = None
    access_level: str = "public"
    allowed_roles: list[str] = Field(default_factory=list)
    bank: str | None = None; product: str | None = None; region: str | None = None; jurisdiction: str | None = None
    @field_validator("access_level")
    @classmethod
    def valid_access(cls, v: str) -> str:
        if v not in ACCESS_LEVELS: raise ValueError(f"access_level must be one of {sorted(ACCESS_LEVELS)}")
        return v
class DocumentRecord(DocumentMetadata):
    document_id: str; filename: str; file_hash: str; status: str = "indexed"; chunk_count: int = 0
class SourceSegment(BaseModel):
    text: str; page_start: int | None = None; page_end: int | None = None; section: str | None = None; heading: str | None = None; location: str | None = None
class ChunkRecord(DocumentMetadata):
    chunk_id: str; document_id: str; text: str; page_start: int | None = None; page_end: int | None = None; section: str | None = None; heading: str | None = None; chunk_index: int; source_location: str | None = None
