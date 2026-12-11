from fastapi import APIRouter, Depends, Request
from ..dependencies import require_internal_service_token
from ...models.retrieval import RetrievalRequest, RetrievalResponse
router=APIRouter(prefix="/internal",tags=["retrieval"])
@router.post("/retrieve",response_model=RetrievalResponse,dependencies=[Depends(require_internal_service_token)])
def retrieve(request: Request, body: RetrievalRequest):
    return request.app.state.retrieval.search(body,getattr(request.state,"role","customer"))
