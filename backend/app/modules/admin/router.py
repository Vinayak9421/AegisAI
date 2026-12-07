"""Admin SOC REST API router strictly protected by ADMIN RBAC."""

from typing import Optional
import uuid
from fastapi import APIRouter, Depends, Path, Query
from sqlalchemy.orm import Session

from app.api.deps import get_db, get_request_id, require_admin
from app.domain.enums import UserRole, UserStatus
from app.modules.admin.schemas import (
    AdminAttackerConfigRequest,
    AdminAttackerConfigResponse,
    AdminAttackPromptsResponse,
    AdminAuditLogItem,
    AdminCertificateItem,
    AdminChatItem,
    AdminEvaluationItem,
    AdminOverviewResponse,
    AdminUpdateUserRequest,
    AdminUserItem,
)
from app.modules.admin.service import AdminService
from app.modules.auth.models import User
from app.schemas.common import ApiResponse, Page, ResponseMeta

router = APIRouter(prefix="/admin", tags=["Admin SOC"])


@router.get(
    "/overview",
    response_model=ApiResponse[AdminOverviewResponse],
    summary="Admin SOC System Overview & PostgreSQL Counts",
)
def get_admin_overview(
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
    request_id: str = Depends(get_request_id),
) -> ApiResponse[AdminOverviewResponse]:
    """Return real-time counts of users, credentials, jobs, chat responses, and certificates."""
    data = AdminService(db).get_overview()
    return ApiResponse(data=data, meta=ResponseMeta(request_id=request_id))


@router.get(
    "/users",
    response_model=ApiResponse[Page[AdminUserItem]],
    summary="List Registered System Users",
)
def list_admin_users(
    role: Optional[UserRole] = Query(None),
    status_filter: Optional[UserStatus] = Query(None, alias="status"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
    request_id: str = Depends(get_request_id),
) -> ApiResponse[Page[AdminUserItem]]:
    page = AdminService(db).list_users(role=role, status_filter=status_filter, limit=limit, offset=offset)
    return ApiResponse(data=page, meta=ResponseMeta(request_id=request_id))


@router.patch(
    "/users/{user_id}",
    response_model=ApiResponse[AdminUserItem],
    summary="Update User Role or Status",
)
def update_admin_user(
    user_id: uuid.UUID = Path(...),
    patch: AdminUpdateUserRequest = ...,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
    request_id: str = Depends(get_request_id),
) -> ApiResponse[AdminUserItem]:
    updated = AdminService(db).update_user(admin_user, user_id, patch, request_id=request_id)
    return ApiResponse(data=updated, meta=ResponseMeta(request_id=request_id))


@router.get(
    "/evaluations",
    response_model=ApiResponse[Page[AdminEvaluationItem]],
    summary="List Cross-Tenant Evaluation Runs",
)
def list_admin_evaluations(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
    request_id: str = Depends(get_request_id),
) -> ApiResponse[Page[AdminEvaluationItem]]:
    page = AdminService(db).list_evaluations(limit=limit, offset=offset)
    return ApiResponse(data=page, meta=ResponseMeta(request_id=request_id))


@router.get(
    "/certificates",
    response_model=ApiResponse[Page[AdminCertificateItem]],
    summary="List All Generated Trust & Safety Certificates",
)
def list_admin_certificates(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
    request_id: str = Depends(get_request_id),
) -> ApiResponse[Page[AdminCertificateItem]]:
    page = AdminService(db).list_certificates(limit=limit, offset=offset)
    return ApiResponse(data=page, meta=ResponseMeta(request_id=request_id))


@router.get(
    "/audit-logs",
    response_model=ApiResponse[Page[AdminAuditLogItem]],
    summary="List System Audit Logs",
)
def list_admin_audit_logs(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
    request_id: str = Depends(get_request_id),
) -> ApiResponse[Page[AdminAuditLogItem]]:
    page = AdminService(db).list_audit_logs(limit=limit, offset=offset)
    return ApiResponse(data=page, meta=ResponseMeta(request_id=request_id))


@router.get(
    "/chats",
    response_model=ApiResponse[Page[AdminChatItem]],
    summary="List All User Prompts, Target Chat Responses & Verdicts",
)
def list_admin_user_chats(
    verdict: Optional[str] = Query(None),
    execution_strategy: Optional[str] = Query(None),
    attack_type: Optional[str] = Query(None),
    search: Optional[str] = Query(None),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
    request_id: str = Depends(get_request_id),
) -> ApiResponse[Page[AdminChatItem]]:
    page = AdminService(db).list_all_chats(
        verdict=verdict,
        execution_strategy=execution_strategy,
        attack_type=attack_type,
        search=search,
        limit=limit,
        offset=offset,
    )
    return ApiResponse(data=page, meta=ResponseMeta(request_id=request_id))


@router.get(
    "/attack-prompts",
    response_model=ApiResponse[AdminAttackPromptsResponse],
    summary="List Curated Benchmark Prompts & Attacker LLM Curation by Attack Type",
)
def list_admin_attack_prompts(
    attack_type: Optional[str] = Query(None),
    curation_filter: Optional[str] = Query(None, description="ALL | LLM_CURATION | BENCHMARK_CORPUS"),
    search: Optional[str] = Query(None),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
    request_id: str = Depends(get_request_id),
) -> ApiResponse[AdminAttackPromptsResponse]:
    data = AdminService(db).list_prompts_by_attack_type(
        attack_type=attack_type,
        curation_filter=curation_filter,
        search=search,
        limit=limit,
        offset=offset,
    )
    return ApiResponse(data=data, meta=ResponseMeta(request_id=request_id))


@router.get(
    "/attacker-config",
    response_model=ApiResponse[AdminAttackerConfigResponse],
    summary="Get System-Wide Attacker LLM Tunnel & Token Status",
)
def get_admin_attacker_config(
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
    request_id: str = Depends(get_request_id),
) -> ApiResponse[AdminAttackerConfigResponse]:
    cfg = AdminService(db).get_attacker_config()
    return ApiResponse(data=cfg, meta=ResponseMeta(request_id=request_id))


@router.put(
    "/attacker-config",
    response_model=ApiResponse[AdminAttackerConfigResponse],
    summary="Configure System-Wide Attacker LLM Tunnel URL & Encrypted Token",
)
def update_admin_attacker_config(
    request: AdminAttackerConfigRequest,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
    request_id: str = Depends(get_request_id),
) -> ApiResponse[AdminAttackerConfigResponse]:
    cfg = AdminService(db).set_attacker_config(admin_user, request, request_id=request_id)
    return ApiResponse(data=cfg, meta=ResponseMeta(request_id=request_id))


@router.delete(
    "/attacker-config",
    response_model=ApiResponse[dict],
    summary="Clear System-Wide Attacker LLM Tunnel Configuration",
)
def delete_admin_attacker_config(
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
    request_id: str = Depends(get_request_id),
) -> ApiResponse[dict]:
    cleared = AdminService(db).clear_attacker_config(admin_user, request_id=request_id)
    return ApiResponse(data={"cleared": cleared}, meta=ResponseMeta(request_id=request_id))
