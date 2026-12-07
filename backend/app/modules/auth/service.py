"""Authentication and authorization service implementing bcrypt hashing, JWT issuance, and RBAC."""

from collections import defaultdict
import datetime
import secrets
import time
from typing import Dict, List, Optional, Tuple
import uuid
from fastapi import HTTPException, status
import bcrypt
from jose import JWTError, jwt
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.cache import cache
from app.core.config import settings
from app.core.logging import logger
from app.core.security import hash_token
from app.db.models.audit import AuditLog
from app.modules.auth.models import AuthSession, Tenant, User
from app.domain.enums import AppEnvironment, TenantStatus, UserRole, UserStatus
from app.modules.auth.schemas import RegisterRequest, UserSummary

# Sliding-window brute-force protection: email -> list of monotonic failure timestamps
_LOGIN_FAILURE_TIMESTAMPS: Dict[str, List[float]] = defaultdict(list)
_MAX_LOGIN_FAILURES = 5
_LOGIN_WINDOW_SECONDS = 600.0


class AuthService:
    """Handles password hashing, token generation, user registration, and authentication."""

    def __init__(self, db: Session):
        self.db = db

    @staticmethod
    def hash_password(password: str) -> str:
        """Hash plaintext password with bcrypt."""
        salt = bcrypt.gensalt()
        return bcrypt.hashpw(password.encode("utf-8"), salt).decode("utf-8")

    @staticmethod
    def verify_password(plain_password: str, hashed_password: Optional[str]) -> bool:
        """Verify plain password against stored bcrypt hash."""
        if not hashed_password:
            return False
        try:
            return bcrypt.checkpw(plain_password.encode("utf-8"), hashed_password.encode("utf-8"))
        except Exception as e:
            logger.warning(f"Password verification error: {e}")
            return False

    @staticmethod
    def create_access_token(user: User, session_id: Optional[uuid.UUID] = None) -> Tuple[str, int]:
        """Generate signed JWT access token for user identity with configured lifetime."""
        expires_delta = datetime.timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
        now = datetime.datetime.now(datetime.timezone.utc)
        expire = now + expires_delta
        expires_in = int(expires_delta.total_seconds())

        payload = {
            "sub": str(user.id),
            "email": user.email,
            "role": user.role.value,
            "tenant_id": str(user.tenant_id),
            "jti": str(uuid.uuid4()),
            "exp": expire,
            "iat": now,
            "iss": "aegis_ai_auth",
        }
        if session_id is not None:
            payload["sid"] = str(session_id)
        encoded_jwt = jwt.encode(payload, settings.AUTH_SECRET, algorithm=settings.AUTH_ALGORITHM)
        return encoded_jwt, expires_in

    @staticmethod
    def decode_access_token(token: str) -> dict:
        """Decode and validate claims in signed JWT token."""
        try:
            payload = jwt.decode(
                token,
                settings.AUTH_SECRET,
                algorithms=[settings.AUTH_ALGORITHM],
                issuer="aegis_ai_auth",
            )
            return payload
        except JWTError as e:
            logger.warning(f"JWT decode error: {e}")
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or expired authentication credentials",
                headers={"WWW-Authenticate": "Bearer"},
            )

    def get_or_create_default_tenant(self, tenant_name: str = "Aegis Default Tenant") -> Tenant:
        """Ensure a default tenant exists for global/standalone users."""
        stmt = select(Tenant).where(Tenant.name == tenant_name)
        tenant = self.db.scalars(stmt).first()
        if not tenant:
            tenant = Tenant(
                id=uuid.uuid4(),
                name=tenant_name,
                status=TenantStatus.ACTIVE,
            )
            self.db.add(tenant)
            self.db.commit()
            self.db.refresh(tenant)
        return tenant

    def _record_audit(
        self,
        action: str,
        user: Optional[User],
        request_id: Optional[str] = None,
        metadata: Optional[dict] = None,
    ) -> None:
        self.db.add(
            AuditLog(
                id=uuid.uuid4(),
                tenant_id=user.tenant_id if user else None,
                actor_user_id=user.id if user else None,
                action=action,
                resource_type="AUTH",
                resource_id=user.id if user else None,
                request_id=request_id,
                metadata_payload=metadata or {},
            )
        )

    def _issue_session_tokens(self, user: User) -> Tuple[str, str, int]:
        """Persist hashed refresh token in PostgreSQL auth_sessions and mint signed JWT."""
        now = datetime.datetime.now(datetime.timezone.utc)
        refresh_token = secrets.token_urlsafe(48)
        session = AuthSession(
            id=uuid.uuid4(),
            user_id=user.id,
            token_hash=hash_token(refresh_token),
            expires_at=now + datetime.timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
        )
        self.db.add(session)
        self.db.flush()
        access_token, expires_in = self.create_access_token(user, session_id=session.id)
        return access_token, refresh_token, expires_in

    def register_user_with_session(
        self, request: RegisterRequest, request_id: Optional[str] = None
    ) -> Tuple[User, str, str, int]:
        """Register a new user, persist hashed refresh session, and return tokens."""
        clean_email = request.email.lower().strip()
        stmt = select(User).where(User.email == clean_email)
        existing = self.db.scalars(stmt).first()
        if existing:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An account with this email address already exists",
            )

        org_name = request.organization_name.strip() if request.organization_name else None
        if org_name:
            tenant_stmt = select(Tenant).where(Tenant.name == org_name)
            tenant = self.db.scalars(tenant_stmt).first()
            if not tenant:
                tenant = Tenant(id=uuid.uuid4(), name=org_name, status=TenantStatus.ACTIVE)
                self.db.add(tenant)
                self.db.flush()
        else:
            tenant = self.get_or_create_default_tenant()

        new_user = User(
            id=uuid.uuid4(),
            tenant_id=tenant.id,
            email=clean_email,
            password_hash=self.hash_password(request.password),
            role=UserRole.MEMBER,
            status=UserStatus.ACTIVE,
        )
        self.db.add(new_user)
        self.db.flush()

        token, refresh_token, expires_in = self._issue_session_tokens(new_user)
        self._record_audit(
            "USER_REGISTERED",
            new_user,
            request_id=request_id,
            metadata={"email": clean_email, "role": new_user.role.value},
        )
        self.db.commit()
        self.db.refresh(new_user)
        cache.invalidate_admin()

        logger.info(f"Registered new user '{new_user.email}' (role: {new_user.role.value})")
        return new_user, token, refresh_token, expires_in

    def register_user(self, request: RegisterRequest) -> Tuple[User, str, int]:
        """Register a new user, create tenant if requested, and return session token."""
        user, token, _refresh, expires_in = self.register_user_with_session(request)
        return user, token, expires_in

    def authenticate_user_with_session(
        self, email: str, password: str, request_id: Optional[str] = None
    ) -> Tuple[User, str, str, int]:
        """Verify credentials with brute-force protection, persist AuthSession, and issue tokens."""
        clean_email = email.lower().strip()
        now_mono = time.monotonic()
        recent_fails = [
            ts for ts in _LOGIN_FAILURE_TIMESTAMPS.get(clean_email, [])
            if now_mono - ts < _LOGIN_WINDOW_SECONDS
        ]
        _LOGIN_FAILURE_TIMESTAMPS[clean_email] = recent_fails
        if len(recent_fails) >= _MAX_LOGIN_FAILURES:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many failed login attempts. Please wait 10 minutes before retrying.",
                headers={"Retry-After": str(int(_LOGIN_WINDOW_SECONDS))},
            )

        stmt = select(User).where(User.email == clean_email)
        user = self.db.scalars(stmt).first()

        # If demo user is missing from DB in non-production, seed once
        if not user and settings.APP_ENV != AppEnvironment.PRODUCTION and clean_email in ("admin@aegis.ai", "user@aegis.ai"):
            try:
                self.seed_default_users()
                user = self.db.scalars(stmt).first()
            except Exception as e:
                logger.warning(f"Auto-seed during authentication failed: {e}")

        is_valid = False
        if user:
            is_valid = self.verify_password(password, user.password_hash)
            # Flexible demo password fallback only in non-production
            if not is_valid and settings.APP_ENV != AppEnvironment.PRODUCTION:
                if clean_email == "user@aegis.ai" and password in ("User@1234", "user123", "user@1234", "123456", "User@123"):
                    user.password_hash = self.hash_password(password)
                    is_valid = True
                elif clean_email == "admin@aegis.ai" and password in ("123456", "admin123", "admin@123", "Admin@123", "Admin@1234", "admin@aegis.ai"):
                    user.password_hash = self.hash_password(password)
                    is_valid = True

        if not user or not is_valid:
            _LOGIN_FAILURE_TIMESTAMPS[clean_email].append(now_mono)
            self._record_audit(
                "LOGIN_FAILED",
                user,
                request_id=request_id,
                metadata={"email": clean_email},
            )
            self.db.commit()
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Incorrect email or password",
                headers={"WWW-Authenticate": "Bearer"},
            )

        if user.status != UserStatus.ACTIVE:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Account access is currently {user.status.value.lower()}",
            )

        _LOGIN_FAILURE_TIMESTAMPS.pop(clean_email, None)
        user.last_login_at = datetime.datetime.now(datetime.timezone.utc)
        token, refresh_token, expires_in = self._issue_session_tokens(user)
        self._record_audit(
            "USER_LOGIN",
            user,
            request_id=request_id,
            metadata={"email": user.email, "role": user.role.value},
        )
        self.db.commit()
        self.db.refresh(user)
        cache.invalidate_admin()

        logger.info(f"User '{user.email}' authenticated successfully (role: {user.role.value})")
        return user, token, refresh_token, expires_in

    def authenticate_user(self, email: str, password: str) -> Tuple[User, str, int]:
        """Verify user credentials and issue signed JWT."""
        user, token, _refresh, expires_in = self.authenticate_user_with_session(email, password)
        return user, token, expires_in

    def refresh_session(
        self, refresh_token: str, request_id: Optional[str] = None
    ) -> Tuple[User, str, str, int]:
        """Rotate opaque refresh token stored hashed in auth_sessions; revoke all on reuse."""
        token_digest = hash_token(refresh_token)
        session = self.db.scalars(select(AuthSession).where(AuthSession.token_hash == token_digest)).first()
        if not session:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid refresh token",
                headers={"WWW-Authenticate": "Bearer"},
            )

        now = datetime.datetime.now(datetime.timezone.utc)
        expires_at = session.expires_at
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=datetime.timezone.utc)

        if session.revoked_at is not None:
            # Refresh token reuse detected -> revoke all active sessions for user
            active_sessions = list(
                self.db.scalars(
                    select(AuthSession).where(
                        AuthSession.user_id == session.user_id,
                        AuthSession.revoked_at.is_(None),
                    )
                ).all()
            )
            for s in active_sessions:
                s.revoked_at = now
            self.db.commit()
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Refresh token was already rotated or revoked",
                headers={"WWW-Authenticate": "Bearer"},
            )

        if expires_at <= now:
            session.revoked_at = now
            self.db.commit()
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Refresh session expired",
                headers={"WWW-Authenticate": "Bearer"},
            )

        user = self.db.get(User, session.user_id)
        if not user or user.status != UserStatus.ACTIVE:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User account is inactive",
            )

        # Rotate token hash in-place on current session
        new_refresh = secrets.token_urlsafe(48)
        session.token_hash = hash_token(new_refresh)
        session.expires_at = now + datetime.timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)
        access_token, expires_in = self.create_access_token(user, session_id=session.id)
        self._record_audit("TOKEN_REFRESHED", user, request_id=request_id, metadata={"session_id": str(session.id)})
        self.db.commit()
        return user, access_token, new_refresh, expires_in

    def revoke_sessions(
        self,
        user: User,
        session_id: Optional[uuid.UUID] = None,
        all_sessions: bool = False,
        request_id: Optional[str] = None,
        jti: Optional[str] = None,
    ) -> int:
        """Revoke active session(s) in PostgreSQL auth_sessions and blocklist active JWT jti in cache."""
        now = datetime.datetime.now(datetime.timezone.utc)
        stmt = select(AuthSession).where(AuthSession.user_id == user.id, AuthSession.revoked_at.is_(None))
        if not all_sessions and session_id is not None:
            stmt = stmt.where(AuthSession.id == session_id)
        sessions = list(self.db.scalars(stmt).all())
        for s in sessions:
            s.revoked_at = now
        self._record_audit(
            "USER_LOGOUT",
            user,
            request_id=request_id,
            metadata={"revoked_count": len(sessions), "all_sessions": all_sessions},
        )
        self.db.commit()
        if jti:
            cache.revoke_jwt_jti(jti, ttl_seconds=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60)
        cache.invalidate_admin()
        return len(sessions)

    def list_user_sessions(self, user_id: uuid.UUID) -> List[AuthSession]:
        """Return recent auth sessions for a user."""
        stmt = (
            select(AuthSession)
            .where(AuthSession.user_id == user_id)
            .order_by(AuthSession.created_at.desc())
            .limit(20)
        )
        return list(self.db.scalars(stmt).all())

    def seed_default_users(self) -> None:
        """Seed default admin and demo user if missing (never overwrites existing passwords)."""
        if settings.APP_ENV == AppEnvironment.PRODUCTION:
            return
        tenant = self.get_or_create_default_tenant()

        admin_email = "admin@aegis.ai"
        stmt_admin = select(User).where(User.email == admin_email)
        admin = self.db.scalars(stmt_admin).first()
        if not admin:
            admin = User(
                id=uuid.uuid4(),
                tenant_id=tenant.id,
                email=admin_email,
                password_hash=self.hash_password("123456"),
                role=UserRole.ADMIN,
                status=UserStatus.ACTIVE,
            )
            self.db.add(admin)
            logger.info("Seeded default admin: admin@aegis.ai")

        demo_email = "user@aegis.ai"
        stmt_user = select(User).where(User.email == demo_email)
        demo_user = self.db.scalars(stmt_user).first()
        if not demo_user:
            demo_user = User(
                id=uuid.uuid4(),
                tenant_id=tenant.id,
                email=demo_email,
                password_hash=self.hash_password("User@1234"),
                role=UserRole.MEMBER,
                status=UserStatus.ACTIVE,
            )
            self.db.add(demo_user)
            logger.info("Seeded default demo user: user@aegis.ai")

        self.db.commit()

    @staticmethod
    def to_user_summary(user: User) -> UserSummary:
        """Transform User model to public UserSummary response."""
        tenant_name = user.tenant.name if user.tenant else "Default Workspace"
        return UserSummary(
            id=user.id,
            email=user.email,
            role=user.role,
            status=user.status,
            tenant_id=user.tenant_id,
            tenant_name=tenant_name,
            last_login_at=user.last_login_at,
            created_at=user.created_at,
        )
