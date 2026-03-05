import uuid
from datetime import datetime, timezone
from sqlalchemy import String, DateTime, ForeignKey, Enum as SAEnum
from sqlalchemy.orm import Mapped, mapped_column, relationship
from apps.gateway.database import Base
import enum


class PrincipalType(str, enum.Enum):
    user = "user"
    service = "service"
    agent = "agent"


class Principal(Base):
    __tablename__ = "principals"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("orgs.id"), nullable=False, index=True)
    passport_sub: Mapped[str | None] = mapped_column(String(255), nullable=True, unique=True, index=True)
    type: Mapped[PrincipalType] = mapped_column(
        SAEnum(PrincipalType, name="principal_type"), default=PrincipalType.user, nullable=False
    )
    display_name: Mapped[str] = mapped_column(String(255), nullable=True)
    email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    enabled: Mapped[bool] = mapped_column(default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )

    # Relationships
    org = relationship("Org", back_populates="principals")
    api_keys = relationship("ApiKey", back_populates="principal", lazy="selectin")
