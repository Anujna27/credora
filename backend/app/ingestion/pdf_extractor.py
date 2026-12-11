from ..core.exceptions import ExtractionError, EmptyDocumentError
from ..models.document import SourceSegment
def extract_pdf(content: bytes) -> list[SourceSegment]:
    try:
        import fitz
        doc=fitz.open(stream=content,filetype="pdf")
    except Exception as e: raise ExtractionError("Could not read the PDF") from e
    out=[]
    for i,page in enumerate(doc):
        text=page.get_text("text").strip()
        if text: out.append(SourceSegment(text=text,page_start=i+1,page_end=i+1,location=f"page {i+1}"))
    if not out: raise EmptyDocumentError("The PDF contains no extractable text")
    return out
