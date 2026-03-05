"""
FastAPI Dependencies — authentication + authorization.
"""

from fastapi import Depends, HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession

from apps.gateway.database import get_db
from apps.gateway.schemas.common import PrincipalContext
from apps.gateway.services.auth_service import (
    authenticate_jwt,
    authenticate_api_key,
    AuthError,
)


async def get_current_principal(
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> PrincipalContext:
    """
    Extract and validate the principal from the request.
    Supports both JWT (Authorization: Bearer <jwt>) and API key (X-API-Key: a3_...).
    """
    # Check for API key first
    api_key = request.headers.get("x-api-key")
    if api_key and api_key.startswith("a3_"):
        try:
            return await authenticate_api_key(api_key, db)
        except AuthError as e:
            raise HTTPException(status_code=e.status_code, detail=e.message)

    # Check Authorization header
    auth_header = request.headers.get("authorization", "")
    if auth_header.startswith("Bearer "):
        token = auth_header[7:]

        # Check if it's an API key in Bearer format
        if token.startswith("a3_"):
            try:
                return await authenticate_api_key(token, db)
            except AuthError as e:
                raise HTTPException(status_code=e.status_code, detail=e.message)

        # Otherwise treat as JWT
        try:
            return await authenticate_jwt(token, db)
        except AuthError as e:
            raise HTTPException(status_code=e.status_code, detail=e.message)

    raise HTTPException(
        status_code=401,
        detail="Missing authentication. Provide X-API-Key header or Authorization: Bearer <token>",
        headers={"WWW-Authenticate": "Bearer"},
    )


async def require_admin(
    principal: PrincipalContext = Depends(get_current_principal),
) -> PrincipalContext:
    """Require gateway.admin scope or owner role."""
    is_admin = (
        "gateway.admin" in principal.scopes
        or "owner" in principal.roles
        or "admin" in principal.roles
    )
    if not is_admin:
        raise HTTPException(
            status_code=403,
            detail="This operation requires gateway.admin scope or owner/admin role",
        )
    return principal
