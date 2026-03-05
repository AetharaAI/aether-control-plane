"""
Usage query/response schemas.
"""

from pydantic import BaseModel, Field
from datetime import datetime, date
from uuid import UUID


class UsageEventResponse(BaseModel):
    id: UUID
    ts: datetime
    request_id: str
    org_id: UUID
    project_id: UUID | None
    principal_id: UUID
    api_key_id: UUID | None
    product_code: str
    route_path: str
    method: str
    status_code: int
    units: dict
    cost_estimate: float | None
    upstream: str | None


class UsageSummaryItem(BaseModel):
    day: date
    product_code: str
    units_sum: dict
    cost_sum: float | None


class UsageQueryParams(BaseModel):
    product_code: str | None = None
    org_id: UUID | None = None
    project_id: UUID | None = None
    principal_id: UUID | None = None
    start: datetime | None = None
    end: datetime | None = None
    cursor: str | None = None
    limit: int = Field(default=50, ge=1, le=200)
