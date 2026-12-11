from ..core.exceptions import EmptyDocumentError
from ..models.document import SourceSegment
def extract_txt(content: bytes) -> list[SourceSegment]:
    text=None
    for enc in ("utf-8","utf-8-sig","cp1252","latin-1"):
        try: text=content.decode(enc); break
        except UnicodeDecodeError: continue
    if not text or not text.strip(): raise EmptyDocumentError("The text file is empty")
    parts=[p.strip() for p in text.replace("\r\n","\n").replace("\r","\n").split("\n\n") if p.strip()]
    return [SourceSegment(text=p,location=f"paragraph {i+1}") for i,p in enumerate(parts)]
