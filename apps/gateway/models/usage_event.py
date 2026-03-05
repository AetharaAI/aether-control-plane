import uuid
from datetime import datetime, timezone
from sqlalchemy import String, DateTime, Integer, Numeric, JSON, Index
from sqlalchemy.orm import Mapped, mapped_column
from apps.gateway.database import Base


class UsageEvent(Base):
    __tablename__ = "usage_events"
    __table_args__ = (
        Index("ix_usage_events_org_ts", "org_id", "ts"),
        Index("ix_usage_events_product_ts", "product_code", "ts"),
        Index("ix_usage_events_principal_ts", "principal_id", "ts"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    ts: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False, index=True
    )
    request_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    trace_id: Mapped[str | None] = mapped_column(String(64), nullable=True)

    # Who
    org_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    project_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    principal_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    api_key_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)

    # What
    product_code: Mapped[str] = mapped_column(String(64), nullable=False)
    route_path: Mapped[str] = mapped_column(String(512), nullable=False)
    method: Mapped[str] = mapped_column(String(8), nullable=False)
    status_code: Mapped[int] = mapped_column(Integer, nullable=False)

    # Units (merged: gateway-measured + downstream X-Aether-Usage)
    units: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    # Example: {"requests": 1, "latency_ms": 234, "bytes_in": 1024, "bytes_out": 8192,
    #           "audio_seconds": 37.2, "tokens_in": 500, "tokens_out": 200}

    cost_estimate: Mapped[float | None] = mapped_column(Numeric(12, 6), nullable=True)
    upstream: Mapped[str | None] = mapped_column(String(255), nullable=True)
