import re
from ..models.document import SourceSegment, DocumentMetadata, ChunkRecord
from .text_cleaner import clean_text
def chunk_segments(document_id: str, segments: list[SourceSegment], metadata: DocumentMetadata, chunk_size: int=700, overlap: int=120) -> list[ChunkRecord]:
    if overlap >= chunk_size: raise ValueError("chunk overlap must be smaller than chunk size")
    chunks=[]; current=""; start=None; end=None; heading=None; section=None; locations=[]; idx=0
    def emit(text, ps, pe, h, sec, locs):
        nonlocal idx
        text=clean_text(text)
        if text:
            chunks.append(ChunkRecord(**metadata.model_dump(),chunk_id=f"{document_id}:{idx}",document_id=document_id,text=text,page_start=ps,page_end=pe,heading=h,section=sec,source_location="; ".join(locs) or None,chunk_index=idx)); idx+=1
    for seg in segments:
        txt=clean_text(seg.text)
        if not txt: continue
        if seg.heading: heading=seg.heading
        if current and len(current)+len(txt)+1 > chunk_size:
            emit(current,start,end,heading,section,locations)
            current=(current[-overlap:] + " " + txt).strip() if overlap else txt
            start,end,locations=seg.page_start,seg.page_end,[seg.location] if seg.location else []
        else:
            current=(current+"\n\n"+txt).strip(); start=seg.page_start if start is None else start; end=seg.page_end or end
            if seg.location: locations.append(seg.location)
        m=re.match(r"^(\d+(?:\.\d+)*)\s",txt)
        if m: section=m.group(1)
    if current: emit(current,start,end,heading,section,locations)
    return chunks
