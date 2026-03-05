"""
API Key Management Endpoints.
All operations require gateway.admin scope or org owner role.
"""

from fastapi import APIRouter, Depends, HTTPException, Header
from sqlalchemy.ext.asyncio import AsyncSession
from uuid import UUID

from apps.gateway.database import get_db
from apps.gateway.schemas.keys import (
    KeyCreateRequest,
    KeyCreateResponse,
    KeyListItem,
    KeyRotateResponse,
    KeyRevokeResponse,
)
from apps.gateway.services import key_service, audit_service
from apps.gateway.api.dependencies import get_current_principal, require_admin
from apps.gateway.schemas.common import PrincipalContext

router = APIRouter(prefix="/v1/keys", tags=["keys"])


@router.post("", response_model=KeyCreateResponse, status_code=201)
async def create_key(
    request: KeyCreateRequest,
    principal: PrincipalContext = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """Create a new API key. Returns plaintext ONCE — save it."""
    result = await key_service.create_key(db, request, principal.principal_id)

    await audit_service.log_audit(
        db=db,
        org_id=principal.org_id,
        principal_id=principal.principal_id,
        action="api_key.create",
        target_type="api_key",
        target_id=str(result.id),
        meta={"name": request.name, "scopes": request.scopes},
    )

    return result


@router.get("", response_model=list[KeyListItem])
async def list_keys(
    principal: PrincipalContext = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """List all API keys for the caller's org. No secrets returned."""
    return await key_service.list_keys(db, principal.org_id)


@router.post("/{key_id}/rotate", response_model=KeyRotateResponse)
async def rotate_key(
    key_id: UUID,
    idempotency_key: str = Header(..., alias="idempotency-key"),
    principal: PrincipalContext = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """Rotate a key — new key issued, old key gets 24h grace period."""
    try:
        result = await key_service.rotate_key(db, key_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))

    await audit_service.log_audit(
        db=db,
        org_id=principal.org_id,
        principal_id=principal.principal_id,
        action="api_key.rotate",
        target_type="api_key",
        target_id=str(key_id),
        meta={"new_key_id": str(result.id), "idempotency_key": idempotency_key},
    )

    return result


@router.post("/{key_id}/revoke", response_model=KeyRevokeResponse)
async def revoke_key(
    key_id: UUID,
    idempotency_key: str = Header(..., alias="idempotency-key"),
    principal: PrincipalContext = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """Revoke a key immediately — no grace period."""
    try:
        result = await key_service.revoke_key(db, key_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))

    await audit_service.log_audit(
        db=db,
        org_id=principal.org_id,
        principal_id=principal.principal_id,
        action="api_key.revoke",
        target_type="api_key",
        target_id=str(key_id),
        meta={"idempotency_key": idempotency_key},
    )

    return result
