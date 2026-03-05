"""
Route management request/response schemas.
"""

from pydantic import BaseModel, Field
from datetime import datetime
from uuid import UUID


class RouteCreateRequest(BaseModel):
    product_code: str = Field(..., max_length=64)
    path_prefix: str = Field(..., max_length=255, description="e.g., /v1/asr")
    upstream_base_url: str = Field(..., max_length=512, description="e.g., https://asr.aetherpro.us")
    strip_prefix: bool = False
    timeout_ms: int = Field(default=60000, ge=1000, le=600000)
    max_body_bytes: int = Field(default=10485760, ge=1024)
    enabled: bool = True
    healthcheck_path: str | None = None
    metadata: dict | None = None


class RouteUpdateRequest(BaseModel):
    product_code: str | None = None
    upstream_base_url: str | None = None
    strip_prefix: bool | None = None
    timeout_ms: int | None = None
    max_body_bytes: int | None = None
    enabled: bool | None = None
    healthcheck_path: str | None = None
    metadata: dict | None = None


class RouteResponse(BaseModel):
    id: UUID
    product_code: str
    path_prefix: str
    upstream_base_url: str
    strip_prefix: bool
    timeout_ms: int
    max_body_bytes: int
    enabled: bool
    healthcheck_path: str | None
    circuit_state: str | None = None  # Populated at runtime from Redis
    created_at: datetime
    updated_at: datetime
