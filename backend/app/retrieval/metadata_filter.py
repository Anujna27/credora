from ..models.document import ChunkRecord
def authorized(c: ChunkRecord, role: str) -> bool:
    return c.access_level == "public" or role in c.allowed_roles or role == c.access_level
def matches(c: ChunkRecord, filters) -> bool:
    if not filters: return True
    for field in ("bank","product","region","category","issuing_authority"):
        value=getattr(filters,field)
        if value is not None and getattr(c,field) != value: return False
    d=filters.effective_on
    if d and ((c.effective_from and c.effective_from > d) or (c.valid_to and c.valid_to < d)): return False
    return True
