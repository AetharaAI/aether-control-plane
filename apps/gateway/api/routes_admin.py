"""
Route Management Admin Endpoints.
"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from uuid import UUID

from apps.gateway.database import get_db
from apps.gateway.models.route import Route
from apps.gateway.schemas.routes import RouteCreateRequest, RouteUpdateRequest, RouteResponse
from apps.gateway.services.routing_service import invalidate_route_cache, get_circuit_state
from apps.gateway.services import audit_service
from apps.gateway.api.dependencies import require_admin
from apps.gateway.schemas.common import PrincipalContext

router = APIRouter(prefix="/v1/routes", tags=["routes"])


@router.get("", response_model=list[RouteResponse])
async def list_routes(
    principal: PrincipalContext = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """List all configured routes."""
    result = await db.execute(select(Route).order_by(Route.path_prefix))
    routes = result.scalars().all()
    items = []
    for r in routes:
        cs = await get_circuit_state(r.id)
        items.append(RouteResponse(
            id=r.id,
            product_code=r.product_code,
            path_prefix=r.path_prefix,
            upstream_base_url=r.upstream_base_url,
            strip_prefix=r.strip_prefix,
            timeout_ms=r.timeout_ms,
            max_body_bytes=r.max_body_bytes,
            enabled=r.enabled,
            healthcheck_path=r.healthcheck_path,
            circuit_state=cs,
            created_at=r.created_at,
            updated_at=r.updated_at,
        ))
    return items


@router.post("", response_model=RouteResponse, status_code=201)
async def create_route(
    request: RouteCreateRequest,
    principal: PrincipalContext = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """Add a new route. This is how you add a new product to the platform."""
    route = Route(
        product_code=request.product_code,
        path_prefix=request.path_prefix,
        upstream_base_url=request.upstream_base_url,
        strip_prefix=request.strip_prefix,
        timeout_ms=request.timeout_ms,
        max_body_bytes=request.max_body_bytes,
        enabled=request.enabled,
        healthcheck_path=request.healthcheck_path,
        metadata_=request.metadata,
    )
    db.add(route)
    await db.flush()
    invalidate_route_cache()

    await audit_service.log_audit(
        db=db,
        org_id=principal.org_id,
        principal_id=principal.principal_id,
        action="route.create",
        target_type="route",
        target_id=str(route.id),
        meta={"path_prefix": request.path_prefix, "upstream": request.upstream_base_url},
    )

    return RouteResponse(
        id=route.id,
        product_code=route.product_code,
        path_prefix=route.path_prefix,
        upstream_base_url=route.upstream_base_url,
        strip_prefix=route.strip_prefix,
        timeout_ms=route.timeout_ms,
        max_body_bytes=route.max_body_bytes,
        enabled=route.enabled,
        healthcheck_path=route.healthcheck_path,
        circuit_state="closed",
        created_at=route.created_at,
        updated_at=route.updated_at,
    )


@router.patch("/{route_id}", response_model=RouteResponse)
async def update_route(
    route_id: UUID,
    request: RouteUpdateRequest,
    principal: PrincipalContext = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """Update a route configuration."""
    route = await db.get(Route, route_id)
    if not route:
        raise HTTPException(status_code=404, detail="Route not found")

    update_data = request.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        if field == "metadata":
            setattr(route, "metadata_", value)
        else:
            setattr(route, field, value)

    await db.flush()
    invalidate_route_cache()

    await audit_service.log_audit(
        db=db,
        org_id=principal.org_id,
        principal_id=principal.principal_id,
        action="route.update",
        target_type="route",
        target_id=str(route_id),
        meta={"updated_fields": list(update_data.keys())},
    )

    cs = await get_circuit_state(route.id)
    return RouteResponse(
        id=route.id,
        product_code=route.product_code,
        path_prefix=route.path_prefix,
        upstream_base_url=route.upstream_base_url,
        strip_prefix=route.strip_prefix,
        timeout_ms=route.timeout_ms,
        max_body_bytes=route.max_body_bytes,
        enabled=route.enabled,
        healthcheck_path=route.healthcheck_path,
        circuit_state=cs,
        created_at=route.created_at,
        updated_at=route.updated_at,
    )


@router.delete("/{route_id}", status_code=204)
async def delete_route(
    route_id: UUID,
    principal: PrincipalContext = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """Delete a route."""
    route = await db.get(Route, route_id)
    if not route:
        raise HTTPException(status_code=404, detail="Route not found")

    await db.delete(route)
    invalidate_route_cache()

    await audit_service.log_audit(
        db=db,
        org_id=principal.org_id,
        principal_id=principal.principal_id,
        action="route.delete",
        target_type="route",
        target_id=str(route_id),
        meta={"path_prefix": route.path_prefix},
    )
