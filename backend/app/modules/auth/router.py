"""Authentication & User Identity API Router."""

from typing import List, Optional
from fastapi import APIRouter, Body, Depends, Header, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_db, get_request_id
from app.modules.auth.models import User
from app.modules.auth.schemas import (
    AuthSessionSummary,
    LoginRequest,
    LogoutRequest,
    RefreshRequest,
    RegisterRequest,
    TokenResponse,
    UserSummary,
)
from app.schemas.common import ApiResponse, ResponseMeta
from app.modules.auth.service import AuthService

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post(
    "/register",
    response_model=ApiResponse[TokenResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Register New User Account",
)
def register(
    request: RegisterRequest,
    db: Session = Depends(get_db),
    request_id: str = Depends(get_request_id),
) -> ApiResponse[TokenResponse]:
    """Register a new user account with role 'MEMBER'."""
    service = AuthService(db)
    user, token, refresh_token, expires_in = service.register_user_with_session(request, request_id=request_id)
    summary = service.to_user_summary(user)

    return ApiResponse(
        data=TokenResponse(
            access_token=token,
            refresh_token=refresh_token,
            token_type="bearer",
            expires_in=expires_in,
            user=summary,
        ),
        meta=ResponseMeta(request_id=request_id),
    )


@router.post(
    "/login",
    response_model=ApiResponse[TokenResponse],
    summary="Authenticate User / Admin",
)
def login(
    request: LoginRequest,
    db: Session = Depends(get_db),
    request_id: str = Depends(get_request_id),
) -> ApiResponse[TokenResponse]:
    """Authenticate user or admin via email and password."""
    service = AuthService(db)
    user, token, refresh_token, expires_in = service.authenticate_user_with_session(
        request.email, request.password, request_id=request_id
    )
    summary = service.to_user_summary(user)

    return ApiResponse(
        data=TokenResponse(
            access_token=token,
            refresh_token=refresh_token,
            token_type="bearer",
            expires_in=expires_in,
            user=summary,
        ),
        meta=ResponseMeta(request_id=request_id),
    )


@router.post(
    "/refresh",
    response_model=ApiResponse[TokenResponse],
    summary="Rotate Refresh Token & Issue Access JWT",
)
def refresh_auth_token(
    request: RefreshRequest,
    db: Session = Depends(get_db),
    request_id: str = Depends(get_request_id),
) -> ApiResponse[TokenResponse]:
    """Rotate refresh token stored hashed in PostgreSQL auth_sessions."""
    service = AuthService(db)
    user, token, new_refresh, expires_in = service.refresh_session(request.refresh_token, request_id=request_id)
    return ApiResponse(
        data=TokenResponse(
            access_token=token,
            refresh_token=new_refresh,
            token_type="bearer",
            expires_in=expires_in,
            user=service.to_user_summary(user),
        ),
        meta=ResponseMeta(request_id=request_id),
    )


@router.post(
    "/logout",
    response_model=ApiResponse[dict],
    summary="Revoke Active Auth Session",
)
def logout(
    body: Optional[LogoutRequest] = Body(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    request_id: str = Depends(get_request_id),
) -> ApiResponse[dict]:
    """Revoke the current (or all) PostgreSQL auth_sessions for this user."""
    service = AuthService(db)
    sid = getattr(current_user, "_active_session_id", None)
    jti = getattr(current_user, "_active_jti", None)
    revoked_count = service.revoke_sessions(
        user=current_user,
        session_id=sid,
        all_sessions=bool(body and body.all_sessions),
        request_id=request_id,
        jti=jti,
    )
    return ApiResponse(
        data={"revoked_sessions": revoked_count},
        meta=ResponseMeta(request_id=request_id),
    )


@router.get(
    "/sessions",
    response_model=ApiResponse[List[AuthSessionSummary]],
    summary="List User Auth Sessions",
)
def list_sessions(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    request_id: str = Depends(get_request_id),
) -> ApiResponse[List[AuthSessionSummary]]:
    """Return active and recent sessions stored in PostgreSQL for the authenticated user."""
    service = AuthService(db)
    rows = service.list_user_sessions(current_user.id)
    return ApiResponse(
        data=[AuthSessionSummary.model_validate(r, from_attributes=True) for r in rows],
        meta=ResponseMeta(request_id=request_id),
    )


@router.get(
    "/me",
    response_model=ApiResponse[UserSummary],
    summary="Get Current Authenticated User",
)
def get_current_user_profile(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    request_id: str = Depends(get_request_id),
) -> ApiResponse[UserSummary]:
    """Return profile, role, and tenant details of the currently authenticated token bearer."""
    service = AuthService(db)
    summary = service.to_user_summary(current_user)
    return ApiResponse(
        data=summary,
        meta=ResponseMeta(request_id=request_id),
    )
