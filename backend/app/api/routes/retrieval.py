from fastapi import APIRouter, Request
from ...models.retrieval import RetrievalRequest, RetrievalResponse
router=APIRouter(prefix="/internal",tags=["retrieval"])
@router.post("/retrieve",response_model=RetrievalResponse)
def retrieve(request: Request, body: RetrievalRequest):
    return request.app.state.retrieval.search(body,getattr(request.state,"role","customer"))
