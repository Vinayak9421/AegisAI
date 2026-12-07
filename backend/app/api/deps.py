"""FastAPI dependency injection providers."""

import datetime
import uuid
from typing import Generator, Optional, Tuple
from fastapi import Depends, Header, HTTPException, Request, status
from sqlalchemy.orm import Session
from app.core.cache import cache
from app.core.config import settings
from app.core.logging import correlation_id_ctx
from app.db.session import get_db
from app.modules.auth.models import AuthSession, Tenant, User
from app.domain.enums import AppEnvironment, UserRole, UserStatus


def get_request_id(request: Request) -> str:
    """Extract or return current request correlation ID."""
    return getattr(request.state, "request_id", None) or correlation_id_ctx.get() or str(uuid.uuid4())


def get_current_tenant_id(
    x_tenant_id: Optional[str] = Header(None, alias="X-Tenant-ID")
) -> Optional[uuid.UUID]:
    """Extract tenant ID from request header for tenant-scoped operations."""
    if x_tenant_id:
        try:
            return uuid.UUID(x_tenant_id)
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid X-Tenant-ID header format",
            )
    return None


def get_current_user(
    authorization: Optional[str] = Header(None, alias="Authorization"),
    db: Session = Depends(get_db),
) -> User:
    """
    Extract and validate JWT Bearer token from Authorization header.
    Verifies active user status and non-revoked AuthSession when sid is present.
    """
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication credentials were not provided or invalid",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token = authorization.split("Bearer ", 1)[1].strip()
    from app.modules.auth.service import AuthService
    payload = AuthService.decode_access_token(token)

    jti = payload.get("jti")
    if jti and cache.is_jwt_jti_revoked(jti):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication token has been revoked",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user_id_str = payload.get("sub")
    if not user_id_str:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Malformed token payload",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        user_uuid = uuid.UUID(user_id_str)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid user ID in token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user = db.get(User, user_uuid)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account no longer exists",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if user.status != UserStatus.ACTIVE:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"User account is {user.status.value.lower()}",
        )

    sid_str = payload.get("sid")
    if sid_str:
        try:
            sid_uuid = uuid.UUID(sid_str)
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid session identifier in token",
                headers={"WWW-Authenticate": "Bearer"},
            )
        auth_sess = db.get(AuthSession, sid_uuid)
        now = datetime.datetime.now(datetime.timezone.utc)
        if not auth_sess or auth_sess.user_id != user.id or auth_sess.revoked_at is not None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authentication session has been revoked",
                headers={"WWW-Authenticate": "Bearer"},
            )
        exp = auth_sess.expires_at
        if exp.tzinfo is None:
            exp = exp.replace(tzinfo=datetime.timezone.utc)
        if exp <= now:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authentication session has expired",
                headers={"WWW-Authenticate": "Bearer"},
            )
        user._active_session_id = sid_uuid
    user._active_jti = jti

    return user


def resolve_principal(
    authorization: Optional[str] = Header(None, alias="Authorization"),
    x_tenant_id: Optional[str] = Header(None, alias="X-Tenant-ID"),
    db: Session = Depends(get_db),
) -> Tuple[uuid.UUID, uuid.UUID, Optional[User]]:
    """
    Resolve (tenant_id, user_id, user_or_none) strictly from verified JWT.
    In non-production, explicit X-Tenant-ID without Bearer is permitted only for automated test fixtures.
    Unauthenticated requests without either are rejected with 401.
    """
    if authorization and authorization.startswith("Bearer "):
        user = get_current_user(authorization=authorization, db=db)
        return user.tenant_id, user.id, user

    if settings.APP_ENV != AppEnvironment.PRODUCTION and x_tenant_id:
        tenant_uuid = get_current_tenant_id(x_tenant_id)
        from app.modules.targets.router import get_or_create_default_principal
        resolved_tenant_id, resolved_user_id = get_or_create_default_principal(db, tenant_uuid)
        return resolved_tenant_id, resolved_user_id, None

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Authentication credentials were not provided",
        headers={"WWW-Authenticate": "Bearer"},
    )


def require_admin(current_user: User = Depends(get_current_user)) -> User:
    """Ensure authenticated user has ADMIN role."""
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrative privileges required to perform this action",
        )
    return current_user


def require_admin_for_mutation(
    authorization: Optional[str] = Header(None, alias="Authorization"),
    db: Session = Depends(get_db),
) -> Optional[User]:
    """
    Enforce ADMIN role for authenticated callers and always in production.
    Blocks MEMBER users with 403 while remaining compatible with unauthenticated dev test fixtures.
    """
    if authorization and authorization.startswith("Bearer "):
        user = get_current_user(authorization=authorization, db=db)
        return require_admin(user)
    if settings.APP_ENV == AppEnvironment.PRODUCTION:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Administrative Bearer token required",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return None
