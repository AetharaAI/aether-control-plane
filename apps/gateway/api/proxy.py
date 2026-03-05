"""
Proxy Endpoint — catch-all reverse proxy for /v1/{product}/* routes.
This is the core data plane of ACP.
"""

import json

from fastapi import APIRouter, Depends, Request, Response, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from apps.gateway.database import get_db
from apps.gateway.api.dependencies import get_current_principal
from apps.gateway.schemas.common import PrincipalContext
from apps.gateway.services.routing_service import (
    resolve_route,
    get_circuit_state,
    record_success,
    record_failure,
    CircuitState,
)
from apps.gateway.services.proxy_service import proxy_request
from apps.gateway.services.rate_limiter import check_rate_limit
from apps.gateway.services.metering_service import emit_usage_event

import structlog

logger = structlog.get_logger()

router = APIRouter(tags=["proxy"])


@router.api_route(
    "/v1/{path:path}",
    methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD"],
)
async def proxy_handler(
    request: Request,
    path: str,
    principal: PrincipalContext = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
):
    """
    Catch-all proxy — resolves route, checks auth/limits, proxies, meters.
    """
    request_id = getattr(request.state, "request_id", "unknown")
    full_path = f"/v1/{path}"

    # --- 1. Route Resolution ---
    route = await resolve_route(full_path, db)
    if not route:
        raise HTTPException(status_code=404, detail=f"No route configured for {full_path}")

    # --- 2. Circuit Breaker Check ---
    circuit = await get_circuit_state(route.id)
    if circuit == CircuitState.OPEN:
        logger.warning("circuit_open", route=route.path_prefix, request_id=request_id)
        return Response(
            content=json.dumps({
                "error": "service_unavailable",
                "message": f"Upstream for {route.product_code} is temporarily unavailable",
                "request_id": request_id,
            }),
            status_code=503,
            media_type="application/json",
        )

    # --- 3. Rate Limit Check ---
    # Get per-key override if present
    key_override = None
    if principal.api_key_id:
        from apps.gateway.models.api_key import ApiKey
        key = await db.get(ApiKey, principal.api_key_id)
        if key and key.rate_limit_override:
            key_override = key.rate_limit_override

    rl_result = await check_rate_limit(principal, route.product_code, db, key_override)

    if not rl_result.allowed:
        return Response(
            content=json.dumps({
                "error": "rate_limit_exceeded",
                "message": "Rate limit exceeded",
                "retry_after": rl_result.retry_after,
                "request_id": request_id,
            }),
            status_code=429,
            media_type="application/json",
            headers={
                "Retry-After": str(rl_result.retry_after),
                "X-RateLimit-Limit": str(rl_result.limit),
                "X-RateLimit-Remaining": "0",
                "X-RateLimit-Reset": str(rl_result.reset),
                "X-Request-Id": request_id,
            },
        )

    # --- 4. Proxy to Upstream ---
    response, usage_units, latency_ms = await proxy_request(request, route, request_id)

    # --- 5. Circuit Breaker Update ---
    if response.status_code >= 500:
        await record_failure(route.id)
    else:
        await record_success(route.id)

    # --- 6. Emit Usage Event (async, non-blocking) ---
    body = await request.body()
    await emit_usage_event(
        request_id=request_id,
        principal=principal,
        product_code=route.product_code,
        route_path=full_path,
        method=request.method,
        status_code=response.status_code,
        latency_ms=latency_ms,
        bytes_in=len(body),
        bytes_out=len(response.body) if hasattr(response, "body") else 0,
        downstream_units=usage_units,
        upstream=route.upstream_base_url,
    )

    # --- 7. Add Rate Limit Headers ---
    response.headers["X-RateLimit-Limit"] = str(rl_result.limit)
    response.headers["X-RateLimit-Remaining"] = str(rl_result.remaining)
    response.headers["X-RateLimit-Reset"] = str(rl_result.reset)

    return response
