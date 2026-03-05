import uuid
from datetime import date, datetime, timezone
from sqlalchemy import String, Date, Numeric, JSON, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from apps.gateway.database import Base


class UsageAggregateDaily(Base):
    __tablename__ = "usage_aggregates_daily"
    __table_args__ = (
        UniqueConstraint("day", "org_id", "project_id", "product_code", name="uq_usage_agg_day"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    day: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    org_id: Mapped[uuid.UUID] = mapped_column(nullable=False, index=True)
    project_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    product_code: Mapped[str] = mapped_column(String(64), nullable=False)
    units_sum: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    # Example: {"requests": 4521, "audio_seconds": 18234.5, "tokens_in": 500000}
    cost_sum: Mapped[float | None] = mapped_column(Numeric(12, 4), nullable=True)
