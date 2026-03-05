"""
Routing Service — data-driven route lookup and circuit breaker.
"""

import time
import uuid
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from apps.gateway.config import get_settings
from apps.gateway.models.route import Route
from apps.gateway.redis_client import get_redis

import structlog

logger = structlog.get_logger()


@dataclass
class ResolvedRoute:
    """A resolved route ready for proxying."""
    id: uuid.UUID
    product_code: str
    path_prefix: str
    upstream_base_url: str
    strip_prefix: bool
    timeout_ms: int
    max_body_bytes: int
    healthcheck_path: str | None


# --- Route Cache (in-memory, short TTL) ---
_route_cache: list[Route] | None = None
_route_cache_ts: float = 0
_ROUTE_CACHE_TTL = 30  # seconds


async def _load_routes(db: AsyncSession) -> list[Route]:
    """Load enabled routes from DB with caching."""
    global _route_cache, _route_cache_ts
    now = time.time()
    if _route_cache and (now - _route_cache_ts) < _ROUTE_CACHE_TTL:
        return _route_cache

    result = await db.execute(
        select(Route).where(Route.enabled == True).order_by(Route.path_prefix.desc())
    )
    _route_cache = list(result.scalars().all())
    _route_cache_ts = now
    return _route_cache


def invalidate_route_cache():
    """Call after route CRUD to bust the cache."""
    global _route_cache, _route_cache_ts
    _route_cache = None
    _route_cache_ts = 0


async def resolve_route(path: str, db: AsyncSession) -> ResolvedRoute | None:
    """Find the matching route for a request path (longest prefix match)."""
    routes = await _load_routes(db)
    for route in routes:
        if path.startswith(route.path_prefix):
            return ResolvedRoute(
                id=route.id,
                product_code=route.product_code,
                path_prefix=route.path_prefix,
                upstream_base_url=route.upstream_base_url,
                strip_prefix=route.strip_prefix,
                timeout_ms=route.timeout_ms,
                max_body_bytes=route.max_body_bytes,
                healthcheck_path=route.healthcheck_path,
            )
    return None


def build_upstream_url(route: ResolvedRoute, original_path: str) -> str:
    """Build the full upstream URL, handling prefix stripping."""
    if route.strip_prefix:
        # Remove the path_prefix from the original path
        remaining = original_path[len(route.path_prefix):]
        if not remaining.startswith("/"):
            remaining = "/" + remaining
    else:
        remaining = original_path

    base = route.upstream_base_url.rstrip("/")
    return f"{base}{remaining}"


# --- Circuit Breaker ---

class CircuitState:
    CLOSED = "closed"
    OPEN = "open"
    HALF_OPEN = "half_open"


async def get_circuit_state(route_id: uuid.UUID) -> str:
    """Get circuit breaker state for a route."""
    r = await get_redis()
    state = await r.get(f"circuit:{route_id}:state")
    return state or CircuitState.CLOSED


async def record_success(route_id: uuid.UUID):
    """Record a successful upstream response — resets failure counter."""
    r = await get_redis()
    pipe = r.pipeline()
    pipe.set(f"circuit:{route_id}:state", CircuitState.CLOSED)
    pipe.delete(f"circuit:{route_id}:failures")
    await pipe.execute()


async def record_failure(route_id: uuid.UUID):
    """Record a failed upstream response — may trip the circuit."""
    settings = get_settings()
    r = await get_redis()

    failures = await r.incr(f"circuit:{route_id}:failures")
    await r.expire(f"circuit:{route_id}:failures", 60)  # Window: 60s

    if failures >= settings.circuit_breaker_failure_threshold:
        await r.set(
            f"circuit:{route_id}:state",
            CircuitState.OPEN,
            ex=settings.circuit_breaker_recovery_timeout,
        )
        logger.warning(
            "circuit_breaker_tripped",
            route_id=str(route_id),
            failures=failures,
            recovery_seconds=settings.circuit_breaker_recovery_timeout,
        )


async def attempt_half_open(route_id: uuid.UUID) -> bool:
    """Transition to half-open if currently open. Returns True if we should try."""
    r = await get_redis()
    state = await r.get(f"circuit:{route_id}:state")

    if state == CircuitState.OPEN:
        # TTL expired means we can try
        return False  # Still open, fail fast

    if state is None or state == CircuitState.CLOSED:
        return True  # Good to go

    return True  # half_open — allow one probe
