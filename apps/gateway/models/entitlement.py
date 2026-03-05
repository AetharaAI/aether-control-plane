import uuid
from datetime import datetime, timezone
from sqlalchemy import String, DateTime, ForeignKey, JSON, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from apps.gateway.database import Base


class Entitlement(Base):
    __tablename__ = "entitlements"
    __table_args__ = (
        UniqueConstraint("org_id", "principal_id", name="uq_entitlements_org_principal"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("orgs.id"), nullable=False, index=True)
    principal_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("principals.id"), nullable=True, index=True)
    plan: Mapped[str] = mapped_column(String(32), default="free", nullable=False)  # free/pro/enterprise
    roles: Mapped[dict] = mapped_column(JSON, default=list)  # ["ProAudio", "Admin"]
    features: Mapped[dict] = mapped_column(JSON, default=dict)  # {"asr": true, "tts": true, "llm.tools.shell": false}
    limits_override: Mapped[dict | None] = mapped_column(JSON, nullable=True)  # Enterprise custom limits
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)  # Cache TTL
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )
