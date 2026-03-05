"""
API Key Service — issue, rotate, revoke keys.
Keys are hashed with argon2id. Plaintext shown once on create/rotate, never stored.
"""

import secrets
import uuid
from datetime import datetime, timedelta, timezone

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from apps.gateway.config import get_settings
from apps.gateway.models.api_key import ApiKey
from apps.gateway.schemas.keys import (
    KeyCreateRequest,
    KeyCreateResponse,
    KeyListItem,
    KeyRotateResponse,
    KeyRevokeResponse,
)

_hasher = PasswordHasher(
    time_cost=2,
    memory_cost=65536,
    parallelism=1,
)


def _generate_key(env: str = "live") -> str:
    """Generate a new API key with prefix: a3_live_<32 chars>"""
    settings = get_settings()
    random_part = secrets.token_urlsafe(24)  # 32 base64 chars
    return f"{settings.api_key_prefix}_{env}_{random_part}"


def _hash_key(plaintext: str) -> str:
    """Hash an API key with argon2id."""
    return _hasher.hash(plaintext)


def verify_key(plaintext: str, key_hash: str) -> bool:
    """Constant-time key verification."""
    try:
        return _hasher.verify(key_hash, plaintext)
    except VerifyMismatchError:
        return False


async def create_key(db: AsyncSession, request: KeyCreateRequest, creator_principal_id: uuid.UUID) -> KeyCreateResponse:
    """Create a new API key. Returns plaintext ONCE."""
    plaintext = _generate_key("live")
    key_hash = _hash_key(plaintext)

    key = ApiKey(
        org_id=request.org_id,
        project_id=request.project_id,
        principal_id=creator_principal_id,
        key_hash=key_hash,
        key_prefix="a3_live",
        key_last4=plaintext[-4:],
        name=request.name,
        scopes=request.scopes,
        product_code=request.product_code,
        ip_allowlist=request.ip_allowlist,
        expires_at=request.expires_at,
    )
    db.add(key)
    await db.flush()

    return KeyCreateResponse(
        id=key.id,
        key=plaintext,
        name=key.name,
        key_prefix=key.key_prefix,
        key_last4=key.key_last4,
        org_id=key.org_id,
        project_id=key.project_id,
        scopes=key.scopes or [],
        product_code=key.product_code,
        created_at=key.created_at,
    )


async def list_keys(db: AsyncSession, org_id: uuid.UUID) -> list[KeyListItem]:
    """List all keys for an org (no secrets)."""
    result = await db.execute(
        select(ApiKey).where(ApiKey.org_id == org_id).order_by(ApiKey.created_at.desc())
    )
    keys = result.scalars().all()
    return [
        KeyListItem(
            id=k.id,
            name=k.name,
            key_prefix=k.key_prefix,
            key_last4=k.key_last4,
            org_id=k.org_id,
            project_id=k.project_id,
            scopes=k.scopes or [],
            product_code=k.product_code,
            created_at=k.created_at,
            last_used_at=k.last_used_at,
            expires_at=k.expires_at,
            revoked_at=k.revoked_at,
            is_active=k.is_active,
        )
        for k in keys
    ]


async def rotate_key(db: AsyncSession, key_id: uuid.UUID) -> KeyRotateResponse:
    """Rotate a key — new key issued, old key gets 24h grace period."""
    settings = get_settings()
    key = await db.get(ApiKey, key_id)
    if not key:
        raise ValueError("Key not found")

    # Grace period for old key
    grace_end = datetime.now(timezone.utc) + timedelta(hours=settings.api_key_grace_period_hours)
    key.revoked_at = datetime.now(timezone.utc)
    key.grace_expires_at = grace_end

    # Generate new key with same metadata
    new_plaintext = _generate_key("live")
    new_key = ApiKey(
        org_id=key.org_id,
        project_id=key.project_id,
        principal_id=key.principal_id,
        key_hash=_hash_key(new_plaintext),
        key_prefix="a3_live",
        key_last4=new_plaintext[-4:],
        name=key.name,
        scopes=key.scopes,
        product_code=key.product_code,
        ip_allowlist=key.ip_allowlist,
        rate_limit_override=key.rate_limit_override,
        expires_at=key.expires_at,
    )
    db.add(new_key)
    await db.flush()

    return KeyRotateResponse(
        id=new_key.id,
        new_key=new_plaintext,
        key_prefix=new_key.key_prefix,
        key_last4=new_key.key_last4,
        old_key_grace_expires_at=grace_end,
    )


async def revoke_key(db: AsyncSession, key_id: uuid.UUID) -> KeyRevokeResponse:
    """Immediately revoke a key — no grace period."""
    key = await db.get(ApiKey, key_id)
    if not key:
        raise ValueError("Key not found")

    now = datetime.now(timezone.utc)
    key.revoked_at = now
    key.grace_expires_at = None  # No grace on explicit revoke

    return KeyRevokeResponse(id=key.id, revoked_at=now)


async def lookup_by_plaintext(db: AsyncSession, plaintext: str) -> ApiKey | None:
    """Look up an API key by its plaintext value. Used by auth middleware."""
    # We can't query by hash directly (argon2 salts are unique),
    # so we filter by prefix to narrow candidates, then verify.
    prefix = plaintext.split("_", 2)
    if len(prefix) < 3:
        return None

    key_prefix = f"{prefix[0]}_{prefix[1]}"
    key_last4 = plaintext[-4:]

    result = await db.execute(
        select(ApiKey).where(
            ApiKey.key_prefix == key_prefix,
            ApiKey.key_last4 == key_last4,
        )
    )
    candidates = result.scalars().all()

    for candidate in candidates:
        if verify_key(plaintext, candidate.key_hash):
            return candidate

    return None
