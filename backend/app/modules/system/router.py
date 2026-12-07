"""Health check endpoints for container orchestrators, load balancers, and monitoring."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import get_db, get_request_id
from app.core.cache import cache
from app.core.config import settings
from app.db.session import check_db_connection, engine
from app.modules.system.schemas import HealthLiveResponse, HealthReadyResponse, SystemConfigResponse
from app.schemas.common import ApiResponse, ResponseMeta

router = APIRouter(tags=["Health"])


@router.get(
    "/system/config",
    response_model=ApiResponse[SystemConfigResponse],
    summary="System Runtime & Judge Configuration",
)
def get_system_config(
    request_id: str = Depends(get_request_id),
) -> ApiResponse[SystemConfigResponse]:
    """Return non-sensitive runtime system configuration including active judge model from .env."""
    db_type = "sqlite" if str(engine.url).startswith("sqlite") else "postgresql"
    return ApiResponse(
        data=SystemConfigResponse(
            judge_provider=settings.JUDGE_PROVIDER,
            judge_model=settings.JUDGE_MODEL,
            environment=settings.APP_ENV,
            version="0.1.0",
            database_type=db_type,
            cache_backend=cache.backend_name,
        ),
        meta=ResponseMeta(request_id=request_id),
    )


@router.get(
    "/health/live",
    response_model=ApiResponse[HealthLiveResponse],
    summary="Public Liveness Endpoint",
)
def health_live(request_id: str = Depends(get_request_id)) -> ApiResponse[HealthLiveResponse]:
    """Process liveness probe; returns 200 without exposing secrets."""
    return ApiResponse(
        data=HealthLiveResponse(
            status="alive",
            environment=settings.APP_ENV,
            version="0.1.0",
        ),
        meta=ResponseMeta(request_id=request_id),
    )


@router.get(
    "/health/ready",
    response_model=ApiResponse[HealthReadyResponse],
    summary="Readiness Endpoint",
)
def health_ready(
    request_id: str = Depends(get_request_id),
) -> ApiResponse[HealthReadyResponse]:
    """Readiness probe; validates core database connectivity."""
    db_ok = check_db_connection()
    if not db_ok:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database connection is unavailable",
        )
    return ApiResponse(
        data=HealthReadyResponse(
            status="ready",
            database="connected",
            environment=settings.APP_ENV,
        ),
        meta=ResponseMeta(request_id=request_id),
    )


@router.get(
    "/health/db",
    response_model=ApiResponse[HealthReadyResponse],
    summary="Database Connectivity Check",
)
def health_db(
    db: Session = Depends(get_db),
    request_id: str = Depends(get_request_id),
) -> ApiResponse[HealthReadyResponse]:
    """Explicit database connection probe through dependency injection."""
    return ApiResponse(
        data=HealthReadyResponse(
            status="ready",
            database="connected",
            environment=settings.APP_ENV,
        ),
        meta=ResponseMeta(request_id=request_id),
    )
