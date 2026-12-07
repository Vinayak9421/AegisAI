"""SystemSetting model for encrypted platform-level configuration (e.g. Admin Attacker Tunnel & Token)."""

from typing import Any, Dict, Optional
from sqlalchemy import LargeBinary, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, JSONBType
from app.db.base_class import TimestampMixin, UUIDPrimaryKeyMixin


class SystemSetting(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Durable platform-level settings with optional encrypted secret envelope."""

    __tablename__ = "system_settings"

    key: Mapped[str] = mapped_column(String(120), unique=True, nullable=False, index=True)
    config_json: Mapped[Dict[str, Any]] = mapped_column(JSONBType, default=dict, nullable=False)
    encrypted_secret: Mapped[Optional[bytes]] = mapped_column(LargeBinary, nullable=True)
    secret_last4: Mapped[Optional[str]] = mapped_column(String(4), nullable=True)
    secret_fingerprint: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    updated_by_email: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
