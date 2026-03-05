import uuid
from datetime import datetime, timezone
from sqlalchemy import String, DateTime, ForeignKey, JSON, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from apps.gateway.database import Base


class ApiKey(Base):
    __tablename__ = "api_keys"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("orgs.id"), nullable=False, index=True)
    project_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("projects.id"), nullable=True)
    principal_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("principals.id"), nullable=False, index=True)

    # Key data — NEVER store plaintext
    key_hash: Mapped[str] = mapped_column(Text, nullable=False)
    key_prefix: Mapped[str] = mapped_column(String(16), nullable=False)  # e.g., "a3_live"
    key_last4: Mapped[str] = mapped_column(String(4), nullable=False)

    # Metadata
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    scopes: Mapped[dict | None] = mapped_column(JSON, default=list)  # ["gateway.admin", "asr.read"]
    product_code: Mapped[str | None] = mapped_column(String(64), nullable=True)  # restrict to specific product
    ip_allowlist: Mapped[list | None] = mapped_column(JSON, nullable=True)  # ["10.0.0.1/24"]
    rate_limit_override: Mapped[dict | None] = mapped_column(JSON, nullable=True)  # per-key limit override

    # Lifecycle
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    grace_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )

    # Relationships
    org = relationship("Org", back_populates="api_keys")
    principal = relationship("Principal", back_populates="api_keys")

    @property
    def is_active(self) -> bool:
        now = datetime.now(timezone.utc)
        if self.revoked_at and self.revoked_at <= now:
            # Check grace period
            if self.grace_expires_at and self.grace_expires_at > now:
                return True
            return False
        if self.expires_at and self.expires_at <= now:
            return False
        return True
