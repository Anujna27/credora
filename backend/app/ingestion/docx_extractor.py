from io import BytesIO
from docx import Document
from ..core.exceptions import ExtractionError, EmptyDocumentError
from ..models.document import SourceSegment
def extract_docx(content: bytes) -> list[SourceSegment]:
    try: d=Document(BytesIO(content))
    except Exception as e: raise ExtractionError("Could not read the DOCX") from e
    out=[]
    for i,p in enumerate(d.paragraphs):
        if p.text.strip(): out.append(SourceSegment(text=p.text.strip(),heading=p.text.strip() if p.style.name.startswith("Heading") else None,location=f"paragraph {i+1}"))
    for i,t in enumerate(d.tables):
        text="\n".join(" | ".join(c.text.strip() for c in row.cells) for row in t.rows)
        if text.strip(): out.append(SourceSegment(text=text,location=f"table {i+1}"))
    if not out: raise EmptyDocumentError("The DOCX contains no extractable text")
    return out
