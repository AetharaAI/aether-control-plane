"""
Health & readiness endpoints.
"""

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import text

from apps.gateway.config import get_settings
from apps.gateway.database import get_db
from apps.gateway.redis_client import get_redis
from apps.gateway.schemas.common import HealthResponse

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
async def health():
    """Liveness probe — returns 200 if the app is up."""
    settings = get_settings()
    return HealthResponse(
        status="ok",
        version=settings.app_version,
        node=settings.node_name,
    )


@router.get("/ready", response_model=HealthResponse)
async def ready(db: AsyncSession = Depends(get_db)):
    """Readiness probe — checks Postgres and Redis."""
    settings = get_settings()
    checks = {}

    # Check Postgres
    try:
        await db.execute(text("SELECT 1"))
        checks["postgres"] = "ok"
    except Exception as e:
        checks["postgres"] = f"error: {e}"

    # Check Redis
    try:
        r = await get_redis()
        await r.ping()
        checks["redis"] = "ok"
    except Exception as e:
        checks["redis"] = f"error: {e}"

    all_ok = all(v == "ok" for v in checks.values())

    return HealthResponse(
        status="ok" if all_ok else "degraded",
        version=settings.app_version,
        node=settings.node_name,
        checks=checks,
    )
