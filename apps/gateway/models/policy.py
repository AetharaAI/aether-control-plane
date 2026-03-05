import uuid
from datetime import datetime, timezone
from sqlalchemy import String, DateTime, JSON, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from apps.gateway.database import Base


class Policy(Base):
    __tablename__ = "policies"
    __table_args__ = (
        UniqueConstraint("plan_tier", "product_code", name="uq_policy_plan_product"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    plan_tier: Mapped[str] = mapped_column(String(32), nullable=False, index=True)  # "free", "pro", "enterprise"
    product_code: Mapped[str] = mapped_column(String(64), nullable=False, index=True)  # "asr", "tts", "llm", etc.
    rate_limit: Mapped[dict] = mapped_column(JSON, nullable=False)
    # Example: {"burst": 10, "per_minute": 60, "per_second": 5}
    quota: Mapped[dict] = mapped_column(JSON, nullable=False)
    # Example: {"daily": {"audio_seconds": 1800, "requests": 1000}, "monthly": {"audio_seconds": 36000}}
    metering_rules: Mapped[dict] = mapped_column(JSON, default=dict)
    # Example: {"units": ["requests", "audio_seconds"], "product_code": "asr"}
    description: Mapped[str | None] = mapped_column(String(512), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )
