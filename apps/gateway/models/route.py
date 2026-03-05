import uuid
from datetime import datetime, timezone
from sqlalchemy import String, DateTime, Integer, Boolean, JSON
from sqlalchemy.orm import Mapped, mapped_column
from apps.gateway.database import Base


class Route(Base):
    __tablename__ = "routes"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    product_code: Mapped[str] = mapped_column(String(64), nullable=False, index=True)  # "asr", "tts", "llm", etc.
    path_prefix: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)  # "/v1/asr"
    upstream_base_url: Mapped[str] = mapped_column(String(512), nullable=False)  # "https://asr.aetherpro.us"
    strip_prefix: Mapped[bool] = mapped_column(Boolean, default=False)
    timeout_ms: Mapped[int] = mapped_column(Integer, default=60000)  # Per-route timeout
    max_body_bytes: Mapped[int] = mapped_column(Integer, default=10485760)  # 10MB default
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    healthcheck_path: Mapped[str | None] = mapped_column(String(255), nullable=True)  # e.g., "/health"
    healthcheck_method: Mapped[str] = mapped_column(String(8), default="GET")
    metadata_: Mapped[dict | None] = mapped_column("metadata", JSON, nullable=True)  # Extra config
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )
