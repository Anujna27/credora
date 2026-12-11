from fastapi import APIRouter, File, Form, UploadFile, HTTPException, Request
from ...models.document import DocumentMetadata
from ...core.exceptions import PolicyMeshError
router=APIRouter(prefix="/documents",tags=["documents"])
def role(request: Request): return getattr(request.state,"role","customer")
@router.post("/upload")
async def upload(request: Request, file: UploadFile=File(...), document_title: str=Form(...), category: str|None=Form(None), issuing_authority: str|None=Form(None), effective_from: str|None=Form(None), valid_to: str|None=Form(None), document_version: str|None=Form(None), access_level: str=Form("public"), allowed_roles: str|None=Form(None), bank: str|None=Form(None), product: str|None=Form(None), region: str|None=Form(None), jurisdiction: str|None=Form(None)):
    content=await file.read()
    if len(content)>request.app.state.settings.max_upload_mb*1024*1024: raise HTTPException(413,"Uploaded file exceeds the configured size limit")
    try:
        meta=DocumentMetadata(document_title=document_title,category=category,issuing_authority=issuing_authority,effective_from=effective_from,valid_to=valid_to,document_version=document_version,access_level=access_level,allowed_roles=[x.strip() for x in (allowed_roles or "").split(",") if x.strip()],bank=bank,product=product,region=region,jurisdiction=jurisdiction)
        doc,duplicate=request.app.state.ingestion.ingest(file.filename or "upload",content,meta); return {"document":doc,"duplicate":duplicate}
    except (PolicyMeshError,ValueError) as e: raise HTTPException(400,str(e)) from e
@router.get("")
def list_documents(request: Request):
    r=role(request); return [d for d in request.app.state.metadata.documents.values() if d.access_level=="public" or r in d.allowed_roles or r==d.access_level]
@router.get("/{document_id}")
def get_document(document_id: str, request: Request):
    d=request.app.state.metadata.documents.get(document_id); r=role(request)
    if not d or not (d.access_level=="public" or r in d.allowed_roles or r==d.access_level): raise HTTPException(404,"Document not found")
    return d
