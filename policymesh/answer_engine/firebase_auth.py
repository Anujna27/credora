"""Fail-closed Firebase ID-token verification for the public answer boundary."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import Header, HTTPException, status

_firebase_auth: Any = None
_firebase_init_error = False

def _get_auth(credentials_path: str):
    global _firebase_auth, _firebase_init_error
    if _firebase_auth is not None:
        return _firebase_auth
    if _firebase_init_error or not credentials_path or not Path(credentials_path).is_file():
        return None
    try:
        import firebase_admin
        from firebase_admin import auth, credentials
        if not firebase_admin._apps:
            firebase_admin.initialize_app(credentials.Certificate(credentials_path))
        _firebase_auth = auth
        return auth
    except Exception:
        _firebase_init_error = True
        return None

def require_firebase_user(
    authorization: str | None = Header(default=None),
    auth_mode: str = "firebase_or_jwt",
    firebase_credentials_path: str = "",
    firebase_project_id: str = "",
) -> dict[str, str]:
    """Verify a Firebase token; never accepts JWT/dev headers on this boundary."""
    if auth_mode != "firebase_or_jwt":
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                            detail="Firebase authentication is not configured.")
    if not authorization:
        raise HTTPException(status_code=401, detail="Authentication required.")
    parts = authorization.split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer" or not parts[1].strip():
        raise HTTPException(status_code=401, detail="Malformed Authorization header.")
    auth = _get_auth(firebase_credentials_path)
    if auth is None:
        raise HTTPException(status_code=503, detail="Firebase authentication is unavailable.")
    try:
        decoded = auth.verify_id_token(parts[1].strip())
    except Exception as exc:
        raise HTTPException(status_code=401, detail="Invalid or expired Firebase token.") from exc
    if firebase_project_id and str(decoded.get("aud") or "").strip() != firebase_project_id:
        raise HTTPException(status_code=401, detail="Invalid Firebase project audience.")
    uid = str(decoded.get("uid") or decoded.get("sub") or "").strip()
    custom_claims = decoded.get("custom_claims")
    custom_role = custom_claims.get("role") if isinstance(custom_claims, dict) else None
    role = str(decoded.get("role") or custom_role or "").lower().strip()
    if not uid or role not in {"customer", "employee", "management", "admin"}:
        raise HTTPException(status_code=403, detail="Verified token lacks an authorized PolicyMesh role.")
    return {"user_id": uid, "role": role}
