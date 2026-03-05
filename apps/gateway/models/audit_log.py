import uuid
from datetime import datetime, timezone
from sqlalchemy import String, DateTime, JSON
from sqlalchemy.orm import Mapped, mapped_column
from apps.gateway.database import Base


class AuditLog(Base):
    __tablename__ = "audit_log"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    ts: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False, index=True
    )
    org_id: Mapped[uuid.UUID] = mapped_column(nullable=False, index=True)
    principal_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    action: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    # e.g., "api_key.create", "api_key.revoke", "route.create", "policy.update"
    target_type: Mapped[str] = mapped_column(String(64), nullable=False)  # "api_key", "route", "policy"
    target_id: Mapped[str] = mapped_column(String(64), nullable=False)
    request_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    meta: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    # Additional context like IP, user-agent, old/new values
