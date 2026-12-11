from pathlib import Path
import hashlib
from .pdf_extractor import extract_pdf
from .docx_extractor import extract_docx
from .txt_extractor import extract_txt
from ..core.exceptions import UnsupportedFileError
ALLOWED = {".pdf": "pdf", ".docx": "docx", ".txt": "txt"}
def file_kind(filename: str, content: bytes) -> str:
    ext=Path(filename).suffix.lower()
    if ext not in ALLOWED: raise UnsupportedFileError("Only PDF, DOCX and TXT files are supported")
    if not content: raise ValueError("The uploaded file is empty")
    if ext == ".pdf" and not content.startswith(b"%PDF-"): raise UnsupportedFileError("File is not a valid PDF")
    if ext == ".docx" and not content.startswith(b"PK"): raise UnsupportedFileError("File is not a valid DOCX")
    return ALLOWED[ext]
def content_hash(content: bytes) -> str: return hashlib.sha256(content).hexdigest()
def extract(kind: str, content: bytes): return {"pdf": extract_pdf, "docx": extract_docx, "txt": extract_txt}[kind](content)
