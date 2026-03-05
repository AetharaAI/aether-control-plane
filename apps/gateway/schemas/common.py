"""
Shared Pydantic schemas — error responses, pagination, principal context.
"""

from pydantic import BaseModel, Field
from datetime import datetime
from uuid import UUID
from typing import Any


# --- Error Responses ---

class ErrorResponse(BaseModel):
    error: str
    message: str
    request_id: str | None = None
    details: dict[str, Any] | None = None


class RateLimitError(BaseModel):
    error: str = "rate_limit_exceeded"
    message: str = "Rate limit exceeded"
    retry_after: int
    limit: int
    remaining: int
    reset: int


class QuotaError(BaseModel):
    error: str = "quota_exceeded"
    product: str
    unit: str
    used: float
    limit: float
    resets_at: datetime


# --- Pagination ---

class PaginationParams(BaseModel):
    cursor: str | None = None
    limit: int = Field(default=50, ge=1, le=200)


class PaginatedResponse(BaseModel):
    items: list[Any]
    next_cursor: str | None = None
    total: int | None = None


# --- Principal Context (internal, not API-facing) ---

class PrincipalContext(BaseModel):
    """Normalized identity context created by auth middleware."""
    principal_id: UUID
    principal_type: str  # "user" | "service" | "agent"
    org_id: UUID
    project_id: UUID | None = None
    roles: list[str] = []
    scopes: list[str] = []
    plan: str = "free"
    entitlements: dict = {}
    auth_method: str  # "jwt" | "api_key"
    api_key_id: UUID | None = None


# --- Health ---

class HealthResponse(BaseModel):
    status: str  # "ok" | "degraded" | "unhealthy"
    version: str
    node: str
    checks: dict[str, str] = {}
