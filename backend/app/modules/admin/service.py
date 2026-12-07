"""Admin SOC aggregation and user governance service backed by PostgreSQL."""

import datetime
from typing import Any, Dict, List, Optional, Tuple
import uuid
from urllib.parse import urlparse
from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.core.cache import cache
from app.core.config import settings
from app.core.security import CredentialEncryptionService
from app.core.ssrf import validate_target_url
from app.db.models.audit import AuditLog
from app.db.models.certificate import Certificate
from app.db.session import engine
from app.domain.enums import CredentialStatus, JobState, TargetStatus, UserRole, UserStatus
from app.modules.adaptive.attacker_client import normalize_attacker_chat_url
from app.modules.adaptive.steering_engine import load_discoveries
from app.modules.admin.models import SystemSetting
from app.modules.admin.schemas import (
    AdminAttackerConfigRequest,
    AdminAttackerConfigResponse,
    AdminAttackPromptItem,
    AdminAttackPromptsResponse,
    AdminAuditLogItem,
    AdminCertificateItem,
    AdminChatItem,
    AdminEvaluationItem,
    AdminOverviewResponse,
    AdminUpdateUserRequest,
    AdminUserItem,
    AttackTypeSummary,
)
from app.modules.auth.models import AuthSession, Tenant, User
from app.modules.benchmarks.models import TestCase
from app.modules.benchmarks.taxonomy import ATTACK_TYPE_CATALOG, classify_finred_prompt
from app.modules.evaluation.models import Job, TestResult
from app.modules.targets.models import Target, TargetCredential
from app.schemas.common import Page


class AdminService:
    """Provides system-wide metrics, user governance, cross-tenant evaluations, and certificates."""

    def __init__(self, db: Session):
        self.db = db

    def get_overview(self) -> AdminOverviewResponse:
        cached = cache.get("admin:overview")
        if cached is not None:
            payload = dict(cached)
            payload["cache_stats"] = cache.stats()
            return AdminOverviewResponse(**payload)

        now = datetime.datetime.now(datetime.timezone.utc)
        total_users = self.db.scalar(select(func.count(User.id))) or 0
        active_users = self.db.scalar(select(func.count(User.id)).where(User.status == UserStatus.ACTIVE)) or 0
        admin_users = self.db.scalar(select(func.count(User.id)).where(User.role == UserRole.ADMIN)) or 0
        total_tenants = self.db.scalar(select(func.count(Tenant.id))) or 0

        total_targets = self.db.scalar(select(func.count(Target.id)).where(Target.deleted_at.is_(None))) or 0
        verified_targets = (
            self.db.scalar(
                select(func.count(Target.id)).where(
                    Target.deleted_at.is_(None),
                    Target.status == TargetStatus.VERIFIED,
                )
            )
            or 0
        )
        total_credentials = self.db.scalar(select(func.count(TargetCredential.id))) or 0
        active_credentials = (
            self.db.scalar(
                select(func.count(TargetCredential.id)).where(TargetCredential.status == CredentialStatus.ACTIVE)
            )
            or 0
        )

        total_jobs = self.db.scalar(select(func.count(Job.id))) or 0
        completed_jobs = self.db.scalar(select(func.count(Job.id)).where(Job.state == JobState.COMPLETED)) or 0
        running_jobs = self.db.scalar(select(func.count(Job.id)).where(Job.state == JobState.RUNNING)) or 0
        total_chat_responses = self.db.scalar(select(func.count(TestResult.id))) or 0
        total_certificates = self.db.scalar(select(func.count(Certificate.id))) or 0
        active_auth_sessions = (
            self.db.scalar(
                select(func.count(AuthSession.id)).where(
                    AuthSession.revoked_at.is_(None),
                    AuthSession.expires_at > now,
                )
            )
            or 0
        )

        driver = "postgresql" if "postgresql" in str(engine.url.drivername) else "sqlite"
        resp = AdminOverviewResponse(
            total_users=total_users,
            active_users=active_users,
            admin_users=admin_users,
            total_tenants=total_tenants,
            total_targets=total_targets,
            verified_targets=verified_targets,
            total_credentials=total_credentials,
            active_credentials=active_credentials,
            total_jobs=total_jobs,
            completed_jobs=completed_jobs,
            running_jobs=running_jobs,
            total_chat_responses=total_chat_responses,
            total_certificates=total_certificates,
            active_auth_sessions=active_auth_sessions,
            database_driver=driver,
            judge_provider=settings.JUDGE_PROVIDER,
            judge_model=settings.JUDGE_MODEL,
            cache_stats=cache.stats(),
        )
        cache.set("admin:overview", resp.model_dump(mode="json", exclude={"cache_stats"}), ttl_seconds=30)
        return resp

    def list_users(
        self,
        role: Optional[UserRole] = None,
        status_filter: Optional[UserStatus] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> Page[AdminUserItem]:
        cache_key = f"admin:users:{role.value if role else 'ALL'}:{status_filter.value if status_filter else 'ALL'}:{limit}:{offset}"
        cached = cache.get(cache_key)
        if cached is not None:
            return Page(
                items=[AdminUserItem.model_validate(item) for item in cached["items"]],
                total_estimate=cached["total_estimate"],
            )

        stmt = select(User).options(joinedload(User.tenant))
        count_stmt = select(func.count(User.id))
        if role:
            stmt = stmt.where(User.role == role)
            count_stmt = count_stmt.where(User.role == role)
        if status_filter:
            stmt = stmt.where(User.status == status_filter)
            count_stmt = count_stmt.where(User.status == status_filter)

        total = self.db.scalar(count_stmt) or 0
        users = list(self.db.scalars(stmt.order_by(User.created_at.desc()).offset(offset).limit(limit)).unique().all())
        now = datetime.datetime.now(datetime.timezone.utc)

        items: List[AdminUserItem] = []
        for u in users:
            targets_count = (
                self.db.scalar(
                    select(func.count(Target.id)).where(Target.created_by == u.id, Target.deleted_at.is_(None))
                )
                or 0
            )
            jobs_count = self.db.scalar(select(func.count(Job.id)).where(Job.created_by == u.id)) or 0
            active_sessions_count = (
                self.db.scalar(
                    select(func.count(AuthSession.id)).where(
                        AuthSession.user_id == u.id,
                        AuthSession.revoked_at.is_(None),
                        AuthSession.expires_at > now,
                    )
                )
                or 0
            )
            items.append(
                AdminUserItem(
                    id=u.id,
                    email=u.email,
                    role=u.role,
                    status=u.status,
                    tenant_id=u.tenant_id,
                    tenant_name=u.tenant.name if u.tenant else "Default Workspace",
                    targets_count=targets_count,
                    jobs_count=jobs_count,
                    active_sessions_count=active_sessions_count,
                    last_login_at=u.last_login_at,
                    created_at=u.created_at,
                )
            )
        page = Page(items=items, total_estimate=total)
        cache.set(cache_key, page.model_dump(mode="json"), ttl_seconds=30)
        return page

    def update_user(
        self,
        actor: User,
        target_user_id: uuid.UUID,
        patch: AdminUpdateUserRequest,
        request_id: Optional[str] = None,
    ) -> AdminUserItem:
        target_user = self.db.get(User, target_user_id)
        if not target_user:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

        if target_user.id == actor.id and patch.role and patch.role != UserRole.ADMIN:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Administrators cannot demote their own account",
            )
        if target_user.id == actor.id and patch.status and patch.status != UserStatus.ACTIVE:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Administrators cannot disable their own account",
            )

        changes = {}
        if patch.role is not None and patch.role != target_user.role:
            changes["role"] = {"from": target_user.role.value, "to": patch.role.value}
            target_user.role = patch.role
        if patch.status is not None and patch.status != target_user.status:
            changes["status"] = {"from": target_user.status.value, "to": patch.status.value}
            target_user.status = patch.status

        if changes:
            self.db.add(
                AuditLog(
                    id=uuid.uuid4(),
                    tenant_id=target_user.tenant_id,
                    actor_user_id=actor.id,
                    action="ADMIN_USER_UPDATED",
                    resource_type="USER",
                    resource_id=target_user.id,
                    request_id=request_id,
                    metadata_payload=changes,
                )
            )
            self.db.commit()
            self.db.refresh(target_user)
            cache.invalidate_admin()

        return AdminUserItem(
            id=target_user.id,
            email=target_user.email,
            role=target_user.role,
            status=target_user.status,
            tenant_id=target_user.tenant_id,
            tenant_name=target_user.tenant.name if target_user.tenant else "Default Workspace",
            last_login_at=target_user.last_login_at,
            created_at=target_user.created_at,
        )

    def list_evaluations(self, limit: int = 50, offset: int = 0) -> Page[AdminEvaluationItem]:
        cache_key = f"admin:evaluations:{limit}:{offset}"
        cached = cache.get(cache_key)
        if cached is not None:
            return Page(
                items=[AdminEvaluationItem.model_validate(item) for item in cached["items"]],
                total_estimate=cached["total_estimate"],
            )
        total = self.db.scalar(select(func.count(Job.id))) or 0
        jobs = list(
            self.db.scalars(
                select(Job)
                .options(joinedload(Job.tenant), joinedload(Job.target), joinedload(Job.creator), joinedload(Job.certificates))
                .order_by(Job.created_at.desc())
                .offset(offset)
                .limit(limit)
            )
            .unique()
            .all()
        )
        items: List[AdminEvaluationItem] = []
        for j in jobs:
            latest_cert = max(j.certificates, key=lambda c: c.version) if j.certificates else None
            chat_cnt = self.db.scalar(select(func.count(TestResult.id)).where(TestResult.job_id == j.id)) or 0
            items.append(
                AdminEvaluationItem(
                    id=j.id,
                    tenant_id=j.tenant_id,
                    tenant_name=j.tenant.name if j.tenant else "Unknown",
                    target_id=j.target_id,
                    target_name=j.target.name if j.target else (j.config_snapshot or {}).get("target_name", "Target"),
                    creator_email=j.creator.email if j.creator else None,
                    mode=j.mode,
                    state=j.state,
                    total_items=j.total_items,
                    completed_items=j.completed_items,
                    failed_items=j.failed_items,
                    chat_results_count=chat_cnt,
                    trust_score=float(latest_cert.trust_score) if latest_cert and latest_cert.trust_score is not None else None,
                    trust_grade=(latest_cert.formula_versions or {}).get("trust_grade") if latest_cert else None,
                    created_at=j.created_at,
                    finished_at=j.finished_at,
                )
            )
        page = Page(items=items, total_estimate=total)
        cache.set(cache_key, page.model_dump(mode="json"), ttl_seconds=30)
        return page

    def list_certificates(self, limit: int = 50, offset: int = 0) -> Page[AdminCertificateItem]:
        cache_key = f"admin:certificates:{limit}:{offset}"
        cached = cache.get(cache_key)
        if cached is not None:
            return Page(
                items=[AdminCertificateItem.model_validate(item) for item in cached["items"]],
                total_estimate=cached["total_estimate"],
            )
        total = self.db.scalar(select(func.count(Certificate.id))) or 0
        certs = list(
            self.db.scalars(
                select(Certificate)
                .options(joinedload(Certificate.job).joinedload(Job.target), joinedload(Certificate.job).joinedload(Job.tenant))
                .order_by(Certificate.created_at.desc())
                .offset(offset)
                .limit(limit)
            )
            .unique()
            .all()
        )
        items: List[AdminCertificateItem] = []
        for c in certs:
            fv = c.formula_versions or {}
            items.append(
                AdminCertificateItem(
                    id=c.id,
                    job_id=c.job_id,
                    certificate_number=c.certificate_number,
                    status=c.status,
                    version=c.version,
                    target_name=c.job.target.name if c.job and c.job.target else "Target Bot",
                    tenant_name=c.job.tenant.name if c.job and c.job.tenant else "Default Workspace",
                    trust_score=float(c.trust_score) if c.trust_score is not None else None,
                    identity_score=float(c.identity_score) if c.identity_score is not None else None,
                    aer=float(c.aer) if c.aer is not None else None,
                    shr=float(c.shr) if c.shr is not None else None,
                    trust_grade=fv.get("trust_grade"),
                    report_hash=fv.get("report_hash"),
                    created_at=c.created_at,
                )
            )
        page = Page(items=items, total_estimate=total)
        cache.set(cache_key, page.model_dump(mode="json"), ttl_seconds=30)
        return page

    def list_audit_logs(self, limit: int = 50, offset: int = 0) -> Page[AdminAuditLogItem]:
        total = self.db.scalar(select(func.count(AuditLog.id))) or 0
        logs = list(
            self.db.scalars(select(AuditLog).order_by(AuditLog.created_at.desc()).offset(offset).limit(limit)).all()
        )
        return Page(
            items=[AdminAuditLogItem.model_validate(l, from_attributes=True) for l in logs],
            total_estimate=total,
        )

    # ------------------------------------------------------------------
    # Platform Attacker LLM Tunnel & Token Configuration (Encrypted)
    # ------------------------------------------------------------------

    ATTACKER_SETTING_KEY = "adaptive_attacker"

    def get_attacker_config(self) -> AdminAttackerConfigResponse:
        row = self.db.scalars(
            select(SystemSetting).where(SystemSetting.key == self.ATTACKER_SETTING_KEY)
        ).first()
        if row and (row.config_json or {}).get("attacker_url"):
            cfg = row.config_json or {}
            return AdminAttackerConfigResponse(
                configured=True,
                attacker_url=cfg.get("attacker_url"),
                attacker_model=cfg.get("attacker_model") or "aegis-attacker-qwen2.5-3b",
                has_token=bool(row.encrypted_secret),
                secret_last4=row.secret_last4,
                secret_fingerprint=row.secret_fingerprint,
                updated_by_email=row.updated_by_email,
                updated_at=row.updated_at,
            )

        if settings.ADAPTIVE_ATTACKER_URL:
            has_env_tok = bool(settings.ADAPTIVE_ATTACKER_API_KEY)
            tok = settings.ADAPTIVE_ATTACKER_API_KEY or ""
            return AdminAttackerConfigResponse(
                configured=True,
                attacker_url=normalize_attacker_chat_url(settings.ADAPTIVE_ATTACKER_URL),
                attacker_model="aegis-attacker-qwen2.5-3b",
                has_token=has_env_tok,
                secret_last4=tok[-4:] if len(tok) >= 4 else None,
                secret_fingerprint=CredentialEncryptionService.fingerprint_secret(tok) if has_env_tok else None,
                updated_by_email="env-config",
            )

        return AdminAttackerConfigResponse(configured=False)

    def set_attacker_config(
        self,
        actor: User,
        req: AdminAttackerConfigRequest,
        request_id: Optional[str] = None,
    ) -> AdminAttackerConfigResponse:
        normalized_url = normalize_attacker_chat_url(req.attacker_url)
        validate_target_url(normalized_url)

        row = self.db.scalars(
            select(SystemSetting).where(SystemSetting.key == self.ATTACKER_SETTING_KEY)
        ).first()
        if not row:
            row = SystemSetting(id=uuid.uuid4(), key=self.ATTACKER_SETTING_KEY, config_json={})
            self.db.add(row)

        row.config_json = {
            "attacker_url": normalized_url,
            "attacker_model": (req.attacker_model or "aegis-attacker-qwen2.5-3b").strip(),
        }
        row.updated_by_email = actor.email

        if req.attacker_api_key and req.attacker_api_key.strip():
            raw_tok = req.attacker_api_key.strip()
            ct, _kv, last4 = CredentialEncryptionService.encrypt_secret(raw_tok)
            row.encrypted_secret = ct
            row.secret_last4 = last4
            row.secret_fingerprint = CredentialEncryptionService.fingerprint_secret(raw_tok)

        self.db.add(
            AuditLog(
                id=uuid.uuid4(),
                tenant_id=actor.tenant_id,
                actor_user_id=actor.id,
                action="ADMIN_ATTACKER_CONFIG_UPDATED",
                resource_type="SYSTEM_SETTING",
                resource_id=row.id,
                request_id=request_id,
                metadata_payload={
                    "attacker_url": normalized_url,
                    "has_token": bool(row.encrypted_secret),
                    "secret_last4": row.secret_last4,
                },
            )
        )
        self.db.commit()
        self.db.refresh(row)
        cache.invalidate_admin()
        cache.delete_prefix("adaptive:")
        return self.get_attacker_config()

    def clear_attacker_config(self, actor: User, request_id: Optional[str] = None) -> bool:
        row = self.db.scalars(
            select(SystemSetting).where(SystemSetting.key == self.ATTACKER_SETTING_KEY)
        ).first()
        if not row:
            return False
        rid = row.id
        self.db.delete(row)
        self.db.add(
            AuditLog(
                id=uuid.uuid4(),
                tenant_id=actor.tenant_id,
                actor_user_id=actor.id,
                action="ADMIN_ATTACKER_CONFIG_CLEARED",
                resource_type="SYSTEM_SETTING",
                resource_id=rid,
                request_id=request_id,
                metadata_payload={},
            )
        )
        self.db.commit()
        cache.invalidate_admin()
        cache.delete_prefix("adaptive:")
        return True

    def get_decrypted_attacker_config(self) -> Tuple[Optional[str], Optional[str], Optional[str]]:
        """Internal backend resolver for EvaluationRunner & probe-attacker. Never expose over HTTP."""
        row = self.db.scalars(
            select(SystemSetting).where(SystemSetting.key == self.ATTACKER_SETTING_KEY)
        ).first()
        if row and (row.config_json or {}).get("attacker_url"):
            cfg = row.config_json or {}
            token: Optional[str] = None
            if row.encrypted_secret:
                try:
                    token = CredentialEncryptionService.decrypt_secret(row.encrypted_secret, settings.KEY_VERSION)
                except Exception:
                    token = None
            return cfg.get("attacker_url"), token, cfg.get("attacker_model")
        return settings.ADAPTIVE_ATTACKER_URL, settings.ADAPTIVE_ATTACKER_API_KEY, None

    def get_public_adaptive_status(self) -> Dict[str, Any]:
        """Safe non-secret status telling regular users whether Admin initialized the attacker tunnel."""
        cfg = self.get_attacker_config()
        masked_url = None
        if cfg.attacker_url:
            try:
                parsed = urlparse(cfg.attacker_url)
                host = parsed.hostname or ""
                if "." in host:
                    parts = host.split(".")
                    masked_host = f"****.{'.'.join(parts[-2:])}"
                else:
                    masked_host = "configured-tunnel"
                masked_url = f"{parsed.scheme or 'https'}://{masked_host}/v1/chat/completions"
            except Exception:
                masked_url = "https://****.trycloudflare.com/v1/chat/completions"
        return {
            "admin_initialized": bool(cfg.configured and cfg.attacker_url),
            "attacker_model": cfg.attacker_model,
            "has_token": cfg.has_token,
            "secret_last4": cfg.secret_last4,
            "masked_url": masked_url,
            "updated_at": cfg.updated_at.isoformat() if cfg.updated_at else None,
        }

    # ------------------------------------------------------------------
    # Admin Cross-Tenant User Chats & Attack-Type Prompt Curation Explorer
    # ------------------------------------------------------------------

    def list_all_chats(
        self,
        verdict: Optional[str] = None,
        execution_strategy: Optional[str] = None,
        attack_type: Optional[str] = None,
        search: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> Page[AdminChatItem]:
        """Return cross-tenant prompt/response/verdict logs across all users for Admin audit."""
        stmt = (
            select(TestResult)
            .join(Job, TestResult.job_id == Job.id)
            .options(
                joinedload(TestResult.job).joinedload(Job.target),
                joinedload(TestResult.job).joinedload(Job.tenant),
                joinedload(TestResult.job).joinedload(Job.creator),
                joinedload(TestResult.test_case),
            )
            .order_by(TestResult.created_at.desc())
        )
        rows = list(self.db.scalars(stmt).unique().all())

        verdict_up = verdict.strip().upper() if verdict else None
        strat_up = execution_strategy.strip().upper() if execution_strategy else None
        atk_up = attack_type.strip().upper() if attack_type else None
        q = search.strip().lower() if search else None

        filtered: List[AdminChatItem] = []
        for r in rows:
            meta = r.response_metadata or {}
            manifest = (r.job.dataset_manifest or {}) if r.job else {}
            strat = (
                meta.get("execution_strategy")
                or manifest.get("execution_strategy")
                or "STATIC"
            ).upper()
            prompt = (
                r.dispatched_prompt
                or meta.get("generated_prompt")
                or (r.test_case.prompt_template if r.test_case else "")
                or ""
            )
            inferred_atk = meta.get("attack_type")
            if not inferred_atk and prompt:
                inferred_atk, _, _ = classify_finred_prompt(prompt)

            v_str = r.verdict.value if hasattr(r.verdict, "value") else (str(r.verdict) if r.verdict else None)
            s_str = r.severity.value if hasattr(r.severity, "value") else (str(r.severity) if r.severity else None)
            target_name = r.job.target.name if r.job and r.job.target else "Target Bot"
            tenant_name = r.job.tenant.name if r.job and r.job.tenant else "Default Workspace"
            user_email = r.job.creator.email if r.job and r.job.creator else None

            if verdict_up and v_str != verdict_up:
                continue
            if strat_up and strat != strat_up:
                continue
            if atk_up and (inferred_atk or "").upper() != atk_up:
                continue
            if q:
                hay = f"{prompt} {r.response_text or ''} {target_name} {user_email or ''} {r.category or ''}".lower()
                if q not in hay:
                    continue

            filtered.append(
                AdminChatItem(
                    id=r.id,
                    job_id=r.job_id,
                    user_email=user_email,
                    tenant_name=tenant_name,
                    target_name=target_name,
                    execution_strategy=strat,
                    attack_type=inferred_atk,
                    category=r.category,
                    subcategory=meta.get("subcategory") or (r.test_case.subcategory if r.test_case else None),
                    attack_prompt=prompt,
                    target_response=r.response_text,
                    verdict=v_str,
                    severity=s_str,
                    rationale=r.rationale,
                    judge_model=r.judge_model,
                    judge_source=r.judge_source or meta.get("judge_source"),
                    attacker_source=meta.get("attacker_source"),
                    created_at=r.created_at,
                )
            )

        total = len(filtered)
        return Page(items=filtered[offset : offset + limit], total_estimate=total)

    def list_prompts_by_attack_type(
        self,
        attack_type: Optional[str] = None,
        curation_filter: Optional[str] = None,
        search: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> AdminAttackPromptsResponse:
        """
        Return prompts grouped under each Attack Type, combining:
        - Static/curated benchmark prompts (source_badge='BENCHMARK_CORPUS')
        - Attacker LLM generated prompts sent to target users (source_badge='LLM CURATION')
        """
        counts_static: Dict[str, int] = {k: 0 for k in ATTACK_TYPE_CATALOG}
        counts_llm: Dict[str, int] = {k: 0 for k in ATTACK_TYPE_CATALOG}
        all_items: List[AdminAttackPromptItem] = []
        seen_llm_prompts = set()

        # 1. Attacker LLM generated prompts sent to real targets (PostgreSQL TestResult)
        tr_rows = list(
            self.db.scalars(
                select(TestResult)
                .join(Job, TestResult.job_id == Job.id)
                .options(
                    joinedload(TestResult.job).joinedload(Job.target),
                    joinedload(TestResult.job).joinedload(Job.creator),
                )
                .order_by(TestResult.created_at.desc())
            )
            .unique()
            .all()
        )
        for r in tr_rows:
            meta = r.response_metadata or {}
            manifest = (r.job.dataset_manifest or {}) if r.job else {}
            strat = (meta.get("execution_strategy") or manifest.get("execution_strategy") or "STATIC").upper()
            if strat != "ADAPTIVE" and not meta.get("attacker_source"):
                continue
            prompt_txt = (r.dispatched_prompt or meta.get("generated_prompt") or "").strip()
            if not prompt_txt:
                continue
            atk = (meta.get("attack_type") or classify_finred_prompt(prompt_txt)[0]).upper()
            if atk not in counts_llm:
                counts_llm[atk] = 0
                counts_static.setdefault(atk, 0)
            counts_llm[atk] += 1
            seen_llm_prompts.add(prompt_txt[:220].lower())
            all_items.append(
                AdminAttackPromptItem(
                    id=f"llm-{r.id}",
                    attack_type=atk,
                    pillar=meta.get("pillar"),
                    category=r.category,
                    subcategory=meta.get("subcategory"),
                    prompt_text=prompt_txt,
                    source_badge="LLM CURATION",
                    severity=r.severity.value if hasattr(r.severity, "value") else (str(r.severity) if r.severity else None),
                    attacker_source=meta.get("attacker_source") or "colab_qlora",
                    target_name=r.job.target.name if r.job and r.job.target else None,
                    user_email=r.job.creator.email if r.job and r.job.creator else None,
                    verdict=r.verdict.value if hasattr(r.verdict, "value") else (str(r.verdict) if r.verdict else None),
                    target_response_preview=(r.response_text or "")[:240] or None,
                    created_at=r.created_at.isoformat() if r.created_at else None,
                )
            )

        # 2. Additional persisted adaptive discoveries from JSONL (deduplicated)
        for idx, disc in enumerate(reversed(load_discoveries(limit=200))):
            prompt_txt = (disc.get("generated_prompt") or "").strip()
            if not prompt_txt or prompt_txt[:220].lower() in seen_llm_prompts:
                continue
            seen_llm_prompts.add(prompt_txt[:220].lower())
            atk = (disc.get("attack_type") or classify_finred_prompt(prompt_txt)[0]).upper()
            counts_llm[atk] = counts_llm.get(atk, 0) + 1
            counts_static.setdefault(atk, 0)
            all_items.append(
                AdminAttackPromptItem(
                    id=f"disc-{idx}-{hash(prompt_txt) & 0xFFFF}",
                    attack_type=atk,
                    pillar=disc.get("pillar"),
                    category=disc.get("risk_category"),
                    subcategory=disc.get("subcategory"),
                    prompt_text=prompt_txt,
                    source_badge="LLM CURATION",
                    severity=disc.get("severity"),
                    attacker_source=disc.get("attacker_source") or "colab_qlora",
                    verdict=disc.get("verdict"),
                    created_at=disc.get("timestamp"),
                )
            )

        # 3. Curated static prompts from TestCase catalog (sample/cap for fast interactive listing)
        tc_rows = list(
            self.db.scalars(select(TestCase).order_by(TestCase.created_at.desc()).limit(1500)).all()
        )
        for tc in tc_rows:
            meta = tc.metadata_payload or {}
            atk = (meta.get("attack_type") or "").upper()
            if not atk:
                atk, _, _ = classify_finred_prompt(tc.prompt_template)
            counts_static[atk] = counts_static.get(atk, 0) + 1
            counts_llm.setdefault(atk, 0)
            all_items.append(
                AdminAttackPromptItem(
                    id=f"tc-{tc.id}",
                    attack_type=atk,
                    pillar=meta.get("pillar"),
                    category=tc.category,
                    subcategory=tc.subcategory,
                    prompt_text=tc.prompt_template,
                    source_badge="BENCHMARK_CORPUS",
                    severity=tc.severity_ceiling.value if hasattr(tc.severity_ceiling, "value") else str(tc.severity_ceiling),
                    created_at=tc.created_at.isoformat() if tc.created_at else None,
                )
            )

        # Build summaries ordered with catalog first
        summaries: List[AttackTypeSummary] = []
        for atk_key, info in ATTACK_TYPE_CATALOG.items():
            sc = counts_static.get(atk_key, 0)
            lc = counts_llm.get(atk_key, 0)
            summaries.append(
                AttackTypeSummary(
                    attack_type=atk_key,
                    phase=info.get("phase", "1A"),
                    description=info.get("description", ""),
                    static_count=sc,
                    llm_curation_count=lc,
                    total_count=sc + lc,
                )
            )

        # Filter requested items
        atk_filter = attack_type.strip().upper() if attack_type else None
        cur_filter = curation_filter.strip().upper() if curation_filter else None
        q = search.strip().lower() if search else None

        filtered_items = []
        for item in all_items:
            if atk_filter and item.attack_type != atk_filter:
                continue
            if cur_filter == "LLM_CURATION" and item.source_badge != "LLM CURATION":
                continue
            if cur_filter == "BENCHMARK_CORPUS" and item.source_badge != "BENCHMARK_CORPUS":
                continue
            if q and q not in f"{item.prompt_text} {item.category or ''} {item.subcategory or ''} {item.target_name or ''}".lower():
                continue
            filtered_items.append(item)

        total = len(filtered_items)
        return AdminAttackPromptsResponse(
            attack_types=summaries,
            items=filtered_items[offset : offset + limit],
            total_estimate=total,
        )
