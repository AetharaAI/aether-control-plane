"""
API Key request/response schemas.
"""

from pydantic import BaseModel, Field
from datetime import datetime
from uuid import UUID


class KeyCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=255, description="Human-readable key name")
    org_id: UUID
    project_id: UUID | None = None
    product_code: str | None = None  # Restrict to specific product
    scopes: list[str] = Field(default_factory=list)  # ["gateway.admin", "asr.read"]
    expires_at: datetime | None = None
    ip_allowlist: list[str] | None = None


class KeyCreateResponse(BaseModel):
    """Returned ONLY on create/rotate — contains plaintext key."""
    id: UUID
    key: str  # PLAINTEXT — SHOWN ONCE, NEVER AGAIN
    name: str
    key_prefix: str
    key_last4: str
    org_id: UUID
    project_id: UUID | None
    scopes: list[str]
    product_code: str | None
    created_at: datetime


class KeyListItem(BaseModel):
    """Key metadata — no secrets."""
    id: UUID
    name: str
    key_prefix: str
    key_last4: str
    org_id: UUID
    project_id: UUID | None
    scopes: list[str]
    product_code: str | None
    created_at: datetime
    last_used_at: datetime | None
    expires_at: datetime | None
    revoked_at: datetime | None
    is_active: bool


class KeyRotateResponse(BaseModel):
    id: UUID
    new_key: str  # PLAINTEXT — SHOWN ONCE
    key_prefix: str
    key_last4: str
    old_key_grace_expires_at: datetime
    message: str = "Old key will remain valid for 24 hours"


class KeyRevokeResponse(BaseModel):
    id: UUID
    revoked_at: datetime
    message: str = "Key revoked immediately"
