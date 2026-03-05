"""
Redis/Valkey connection manager.
"""

import redis.asyncio as redis
from apps.gateway.config import get_settings

_pool: redis.Redis | None = None


async def get_redis() -> redis.Redis:
    """Get the shared Redis connection pool."""
    global _pool
    if _pool is None:
        settings = get_settings()
        _pool = redis.from_url(
            settings.redis_url,
            decode_responses=True,
            max_connections=20,
        )
    return _pool


async def init_redis():
    """Verify Redis connectivity on startup."""
    r = await get_redis()
    await r.ping()


async def close_redis():
    """Close Redis pool on shutdown."""
    global _pool
    if _pool:
        await _pool.aclose()
        _pool = None
