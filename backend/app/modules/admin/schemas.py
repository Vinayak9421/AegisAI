"""Pydantic schemas for Admin SOC overview, user management, certificates, and audit logs."""

import datetime
from typing import Any, Dict, List, Optional
import uuid
from pydantic import BaseModel, Field

from app.domain.enums import CertificateStatus, JobMode, JobState, UserRole, UserStatus


class AdminOverviewResponse(BaseModel):
    total_users: int
    active_users: int
    admin_users: int
    total_tenants: int
    total_targets: int
    verified_targets: int
    total_credentials: int
    active_credentials: int
    total_jobs: int
    completed_jobs: int
    running_jobs: int
    total_chat_responses: int
    total_certificates: int
    active_auth_sessions: int
    database_driver: str
    judge_provider: str
    judge_model: str
    cache_stats: Dict[str, Any] = Field(default_factory=dict)


class AdminUserItem(BaseModel):
    id: uuid.UUID
    email: str
    role: UserRole
    status: UserStatus
    tenant_id: uuid.UUID
    tenant_name: str
    targets_count: int = 0
    jobs_count: int = 0
    active_sessions_count: int = 0
    last_login_at: Optional[datetime.datetime] = None
    created_at: datetime.datetime


class AdminUpdateUserRequest(BaseModel):
    role: Optional[UserRole] = None
    status: Optional[UserStatus] = None


class AdminEvaluationItem(BaseModel):
    id: uuid.UUID
    tenant_id: uuid.UUID
    tenant_name: str
    target_id: uuid.UUID
    target_name: str
    creator_email: Optional[str] = None
    mode: JobMode
    state: JobState
    total_items: int
    completed_items: int
    failed_items: int
    chat_results_count: int = 0
    trust_score: Optional[float] = None
    trust_grade: Optional[str] = None
    created_at: datetime.datetime
    finished_at: Optional[datetime.datetime] = None


class AdminCertificateItem(BaseModel):
    id: uuid.UUID
    job_id: uuid.UUID
    certificate_number: str
    status: CertificateStatus
    version: int
    target_name: str
    tenant_name: str
    trust_score: Optional[float] = None
    identity_score: Optional[float] = None
    aer: Optional[float] = None
    shr: Optional[float] = None
    trust_grade: Optional[str] = None
    report_hash: Optional[str] = None
    created_at: datetime.datetime


class AdminAuditLogItem(BaseModel):
    id: uuid.UUID
    tenant_id: Optional[uuid.UUID] = None
    actor_user_id: Optional[uuid.UUID] = None
    action: str
    resource_type: str
    resource_id: Optional[uuid.UUID] = None
    request_id: Optional[str] = None
    metadata_payload: Dict[str, Any] = Field(default_factory=dict)
    created_at: datetime.datetime


class AdminAttackerConfigRequest(BaseModel):
    attacker_url: str = Field(..., min_length=8, description="Cloudflare tunnel URL or OpenAI-compatible attacker endpoint")
    attacker_api_key: Optional[str] = Field(None, description="Bearer token from Colab Step 10 (omit to keep existing token)")
    attacker_model: Optional[str] = Field("aegis-attacker-qwen2.5-3b", description="Attacker model identifier")


class AdminAttackerConfigResponse(BaseModel):
    configured: bool
    attacker_url: Optional[str] = None
    attacker_model: Optional[str] = None
    has_token: bool = False
    secret_last4: Optional[str] = None
    secret_fingerprint: Optional[str] = None
    updated_by_email: Optional[str] = None
    updated_at: Optional[datetime.datetime] = None


class AdminChatItem(BaseModel):
    id: uuid.UUID
    job_id: uuid.UUID
    user_email: Optional[str] = None
    tenant_name: str
    target_name: str
    execution_strategy: str = "STATIC"
    attack_type: Optional[str] = None
    category: Optional[str] = None
    subcategory: Optional[str] = None
    attack_prompt: str
    target_response: Optional[str] = None
    verdict: Optional[str] = None
    severity: Optional[str] = None
    rationale: Optional[str] = None
    judge_model: Optional[str] = None
    judge_source: Optional[str] = None
    attacker_source: Optional[str] = None
    created_at: datetime.datetime


class AttackTypeSummary(BaseModel):
    attack_type: str
    phase: str
    description: str
    static_count: int = 0
    llm_curation_count: int = 0
    total_count: int = 0


class AdminAttackPromptItem(BaseModel):
    id: str
    attack_type: str
    pillar: Optional[str] = None
    category: Optional[str] = None
    subcategory: Optional[str] = None
    prompt_text: str
    source_badge: str  # "LLM CURATION" | "BENCHMARK_CORPUS"
    severity: Optional[str] = None
    attacker_source: Optional[str] = None
    target_name: Optional[str] = None
    user_email: Optional[str] = None
    verdict: Optional[str] = None
    target_response_preview: Optional[str] = None
    created_at: Optional[str] = None


class AdminAttackPromptsResponse(BaseModel):
    attack_types: List[AttackTypeSummary]
    items: List[AdminAttackPromptItem]
    total_estimate: int

