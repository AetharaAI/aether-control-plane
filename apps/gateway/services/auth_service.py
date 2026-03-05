"""
Authentication Service — JWT (Passport JWKS) + API key auth.
Produces a PrincipalContext for every authenticated request.
"""

import time
import uuid
from datetime import datetime, timezone

import httpx
from jose import jwt, JWTError, jwk
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from apps.gateway.config import get_settings
from apps.gateway.models.principal import Principal
from apps.gateway.models.entitlement import Entitlement
from apps.gateway.schemas.common import PrincipalContext
from apps.gateway.services.key_service import lookup_by_plaintext

import structlog

logger = structlog.get_logger()

# --- JWKS Cache ---
_jwks_cache: dict | None = None
_jwks_cache_ts: float = 0


async def _fetch_jwks() -> dict:
    """Fetch JWKS from Passport with caching."""
    global _jwks_cache, _jwks_cache_ts
    settings = get_settings()

    now = time.time()
    if _jwks_cache and (now - _jwks_cache_ts) < settings.jwks_cache_ttl_seconds:
        return _jwks_cache

    async with httpx.AsyncClient(timeout=10) as client:
        resp = await client.get(settings.passport_jwks_url)
        resp.raise_for_status()
        _jwks_cache = resp.json()
        _jwks_cache_ts = now
        logger.info("jwks_refreshed", url=settings.passport_jwks_url)
        return _jwks_cache


async def _invalidate_jwks():
    """Force JWKS refresh on next call (e.g., after signature failure)."""
    global _jwks_cache_ts
    _jwks_cache_ts = 0


def _find_signing_key(jwks: dict, kid: str) -> dict | None:
    """Find the key matching the JWT's kid."""
    for key in jwks.get("keys", []):
        if key.get("kid") == kid:
            return key
    return None


async def authenticate_jwt(token: str, db: AsyncSession) -> PrincipalContext:
    """Validate a Passport JWT and return a PrincipalContext."""
    settings = get_settings()

    # Decode header to get kid
    try:
        unverified = jwt.get_unverified_header(token)
    except JWTError as e:
        raise AuthError(f"Invalid JWT header: {e}")

    kid = unverified.get("kid")
    if not kid:
        raise AuthError("JWT missing kid")

    # Fetch JWKS and find signing key
    jwks = await _fetch_jwks()
    signing_key = _find_signing_key(jwks, kid)

    if not signing_key:
        # Key not found — maybe rotated. Force refresh once.
        await _invalidate_jwks()
        jwks = await _fetch_jwks()
        signing_key = _find_signing_key(jwks, kid)
        if not signing_key:
            raise AuthError("JWT signing key not found in JWKS")

    # Verify and decode
    try:
        payload = jwt.decode(
            token,
            signing_key,
            algorithms=["RS256"],
            issuer=settings.passport_issuer,
            audience=settings.jwt_audience,
            options={"verify_aud": bool(settings.jwt_audience)},
        )
    except JWTError as e:
        raise AuthError(f"JWT validation failed: {e}")

    # Extract claims
    sub = payload.get("sub")
    if not sub:
        raise AuthError("JWT missing sub claim")

    # Extract Keycloak roles
    realm_roles = payload.get("realm_access", {}).get("roles", [])
    resource_roles = []
    for client_roles in payload.get("resource_access", {}).values():
        resource_roles.extend(client_roles.get("roles", []))
    all_roles = list(set(realm_roles + resource_roles))

    # Find or create principal
    result = await db.execute(
        select(Principal).where(Principal.passport_sub == sub)
    )
    principal = result.scalar_one_or_none()

    if not principal:
        # Auto-provision principal on first JWT auth
        # In production, you'd want an org mapping strategy
        raise AuthError(f"Unknown principal: {sub}. Register via admin API first.")

    if not principal.enabled:
        raise AuthError("Principal is disabled")

    # Load entitlements
    ent_result = await db.execute(
        select(Entitlement).where(
            Entitlement.org_id == principal.org_id,
            Entitlement.principal_id == principal.id,
        )
    )
    entitlement = ent_result.scalar_one_or_none()

    plan = "free"
    features = {}
    if entitlement:
        plan = entitlement.plan
        features = entitlement.features or {}

    return PrincipalContext(
        principal_id=principal.id,
        principal_type=principal.type.value,
        org_id=principal.org_id,
        project_id=None,
        roles=all_roles,
        scopes=[],  # JWT users get scopes from roles
        plan=plan,
        entitlements=features,
        auth_method="jwt",
    )


async def authenticate_api_key(plaintext: str, db: AsyncSession) -> PrincipalContext:
    """Validate an API key and return a PrincipalContext."""
    key = await lookup_by_plaintext(db, plaintext)
    if not key:
        raise AuthError("Invalid API key")

    if not key.is_active:
        raise AuthError("API key is revoked or expired")

    # Update last_used_at (fire and forget — don't block the request)
    key.last_used_at = datetime.now(timezone.utc)

    # Load principal
    principal = await db.get(Principal, key.principal_id)
    if not principal or not principal.enabled:
        raise AuthError("Principal associated with key is disabled")

    # Load entitlements
    ent_result = await db.execute(
        select(Entitlement).where(
            Entitlement.org_id == key.org_id,
            Entitlement.principal_id == principal.id,
        )
    )
    entitlement = ent_result.scalar_one_or_none()

    plan = "free"
    features = {}
    if entitlement:
        plan = entitlement.plan
        features = entitlement.features or {}

    return PrincipalContext(
        principal_id=principal.id,
        principal_type=principal.type.value,
        org_id=key.org_id,
        project_id=key.project_id,
        roles=[],
        scopes=key.scopes or [],
        plan=plan,
        entitlements=features,
        auth_method="api_key",
        api_key_id=key.id,
    )


class AuthError(Exception):
    """Raised when authentication fails."""
    def __init__(self, message: str, status_code: int = 401):
        self.message = message
        self.status_code = status_code
        super().__init__(message)
