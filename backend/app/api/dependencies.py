import hmac
from fastapi import Header, HTTPException, Request

def require_internal_service_token(
    request: Request,
    x_service_token: str | None = Header(default=None, alias="X-Service-Token"),
) -> None:
    """Authenticate trusted internal callers using a configured shared secret."""
    configured = (getattr(request.app.state.settings, "internal_service_token", None) or "").strip()
    if not configured:
        raise HTTPException(status_code=503, detail="Internal service authentication is not configured")
    if not x_service_token or not hmac.compare_digest(x_service_token, configured):
        raise HTTPException(status_code=401, detail="Invalid or missing service token")
