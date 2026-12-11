from __future__ import annotations

import hmac
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import jwt
from fastapi import Depends, Header, HTTPException, status

from app.config import Settings, get_settings
from app.schemas import RoleType, UserContext

VALID_ROLES: set[str] = {"student", "faculty", "admin"}
_firebase_app = None


def _get_firebase_auth(settings: Settings):
    global _firebase_app
    if not settings.firebase_credentials_path:
        return None
    cred_path = Path(settings.firebase_credentials_path)
    if not cred_path.exists():
        return None
    try:
        import firebase_admin
        from firebase_admin import auth as fb_auth
        from firebase_admin import credentials

        if _firebase_app is None:
            if not firebase_admin._apps:
                cred = credentials.Certificate(str(cred_path))
                _firebase_app = firebase_admin.initialize_app(cred)
            else:
                _firebase_app = firebase_admin.get_app()
        return fb_auth
    except Exception:
        return None


def create_access_token(
    user_id: str,
    role: RoleType,
    department: str | None = None,
    scheme: str | None = None,
    admission_year: int | None = None,
    expires_minutes: int = 120,
    settings: Settings | None = None,
) -> str:
    cfg = settings or get_settings()
    now = datetime.now(timezone.utc)
    payload: dict[str, Any] = {
        "sub": user_id,
        "role": role,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=expires_minutes)).timestamp()),
    }
    if department:
        payload["department"] = department
    if scheme:
        payload["scheme"] = scheme
    if admission_year is not None:
        payload["admission_year"] = admission_year
    return jwt.encode(payload, cfg.jwt_secret, algorithm=cfg.jwt_algorithm)


def _validate_role(raw_role: Any) -> RoleType:
    if not isinstance(raw_role, str) or raw_role.lower() not in VALID_ROLES:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid or missing institutional role claim.",
        )
    return raw_role.lower()  # type: ignore[return-value]


def _decode_bearer_token(token: str, settings: Settings) -> UserContext:
    if settings.auth_mode == "firebase_or_jwt":
        fb_auth = _get_firebase_auth(settings)
        if fb_auth is not None:
            try:
                decoded = fb_auth.verify_id_token(token)
                role = _validate_role(decoded.get("role"))
                return UserContext(
                    user_id=str(decoded.get("uid") or decoded.get("sub")),
                    role=role,
                    department=decoded.get("department"),
                    scheme=decoded.get("scheme"),
                    admission_year=decoded.get("admission_year"),
                    auth_source="firebase",
                )
            except HTTPException:
                raise
            except Exception:
                # Fall through to HS256 JWT verification if token is an internal JWT
                pass

    try:
        payload = jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
    except jwt.ExpiredSignatureError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication token expired.") from exc
    except jwt.InvalidTokenError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid authentication token.") from exc

    sub = payload.get("sub") or payload.get("user_id")
    if not sub:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token missing subject claim.")
    role = _validate_role(payload.get("role"))
    return UserContext(
        user_id=str(sub),
        role=role,
        department=payload.get("department"),
        scheme=payload.get("scheme"),
        admission_year=payload.get("admission_year"),
        auth_source="jwt",
    )


def get_current_user(
    authorization: str | None = Header(default=None),
    x_service_token: str | None = Header(default=None),
    x_user_id: str | None = Header(default=None),
    x_user_role: str | None = Header(default=None),
    x_user_department: str | None = Header(default=None),
    x_user_scheme: str | None = Header(default=None),
    x_user_admission_year: int | None = Header(default=None),
    settings: Settings = Depends(get_settings),
) -> UserContext:
    # 1. Trusted internal service-to-service call (e.g., Person 4 backend forwarding verified user context)
    if x_service_token and settings.internal_service_token:
        if not hmac.compare_digest(x_service_token, settings.internal_service_token):
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid internal service token.")
        role = _validate_role(x_user_role)
        return UserContext(
            user_id=x_user_id or f"service-{role}",
            role=role,
            department=x_user_department,
            scheme=x_user_scheme,
            admission_year=x_user_admission_year,
            auth_source="service_token",
        )

    # 2. Standard Bearer token (Firebase ID token or HS256 JWT)
    if authorization:
        parts = authorization.split(" ", 1)
        if len(parts) != 2 or parts[0].lower() != "bearer" or not parts[1].strip():
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Malformed Authorization header.")
        return _decode_bearer_token(parts[1].strip(), settings)

    # 3. Explicit development header mode (strictly forbidden in production)
    if settings.auth_mode == "dev_headers" and settings.app_env != "production":
        if not x_user_role:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Missing X-User-Role header in dev_headers mode.",
            )
        role = _validate_role(x_user_role)
        return UserContext(
            user_id=x_user_id or f"dev-{role}",
            role=role,
            department=x_user_department,
            scheme=x_user_scheme,
            admission_year=x_user_admission_year,
            auth_source="dev_headers",
        )

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Authentication required. Provide a valid Bearer token.",
    )


def require_internal_service_token(
    x_service_token: str | None = Header(default=None),
    settings: Settings = Depends(get_settings),
) -> None:
    if not settings.internal_service_token:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Internal service authentication is not configured.",
        )
    if not x_service_token or not hmac.compare_digest(x_service_token, settings.internal_service_token):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="A valid X-Service-Token is required.",
        )


def require_roles(*allowed_roles: RoleType):
    allowed = set(allowed_roles)

    def _dependency(user: UserContext = Depends(get_current_user)) -> UserContext:
        if user.role not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Role '{user.role}' is not authorized for this operation.",
            )
        return user

    return _dependency


def is_record_authorized(
    user: UserContext,
    allowed_roles: list[str] | None,
    allowed_departments: list[str] | None = None,
) -> bool:
    """Pre-retrieval document-level access control check.

    Enforces strict role membership before any chunk or rule enters retrieval scoring,
    Z3 verification, or LLM context assembly.
    """
    roles = [r.lower() for r in (allowed_roles or [])]
    if not roles or user.role.lower() not in roles:
        return False

    depts = [d.strip().lower() for d in (allowed_departments or []) if d and d.strip()]
    if depts and user.role != "admin":
        if not user.department or user.department.strip().lower() not in depts:
            return False
    return True
