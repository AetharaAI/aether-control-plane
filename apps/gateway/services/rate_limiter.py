"""
Rate Limiter — sliding window counter in Valkey/Redis.
"""

import time
import uuid
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from apps.gateway.config import get_settings
from apps.gateway.models.policy import Policy
from apps.gateway.redis_client import get_redis
from apps.gateway.schemas.common import PrincipalContext

import structlog

logger = structlog.get_logger()


@dataclass
class RateLimitResult:
    allowed: bool
    limit: int
    remaining: int
    reset: int  # Unix timestamp
    retry_after: int | None = None  # seconds


# --- Policy Cache ---
_policy_cache: dict[str, Policy] = {}
_policy_cache_ts: float = 0
_POLICY_CACHE_TTL = 60


async def _get_policy(db: AsyncSession, plan: str, product_code: str) -> Policy | None:
    """Load rate limit policy with caching."""
    global _policy_cache, _policy_cache_ts

    now = time.time()
    if (now - _policy_cache_ts) > _POLICY_CACHE_TTL:
        _policy_cache = {}
        _policy_cache_ts = now

    cache_key = f"{plan}:{product_code}"
    if cache_key in _policy_cache:
        return _policy_cache[cache_key]

    result = await db.execute(
        select(Policy).where(
            Policy.plan_tier == plan,
            Policy.product_code == product_code,
        )
    )
    policy = result.scalar_one_or_none()

    # Fallback: try "free" tier if specific plan not found
    if not policy and plan != "free":
        result = await db.execute(
            select(Policy).where(
                Policy.plan_tier == "free",
                Policy.product_code == product_code,
            )
        )
        policy = result.scalar_one_or_none()

    if policy:
        _policy_cache[cache_key] = policy
    return policy


async def check_rate_limit(
    principal: PrincipalContext,
    product_code: str,
    db: AsyncSession,
    key_override: dict | None = None,
) -> RateLimitResult:
    """
    Check rate limit using sliding window counter.
    Returns RateLimitResult with allow/deny and headers.
    """
    settings = get_settings()

    if not settings.rate_limit_enabled:
        return RateLimitResult(allowed=True, limit=999999, remaining=999999, reset=0)

    # Determine effective limit
    per_minute = 60  # Default fallback

    if key_override and "per_minute" in key_override:
        per_minute = key_override["per_minute"]
    else:
        policy = await _get_policy(db, principal.plan, product_code)
        if policy and policy.rate_limit:
            per_minute = policy.rate_limit.get("per_minute", 60)

    # Sliding window counter
    r = await get_redis()
    now = time.time()
    window_start = now - 60  # 1-minute window
    window_key = f"rl:{principal.org_id}:{principal.principal_id}:{product_code}"

    pipe = r.pipeline()
    # Remove expired entries
    pipe.zremrangebyscore(window_key, "-inf", window_start)
    # Count current entries
    pipe.zcard(window_key)
    # Add current request (score = timestamp, member = unique)
    pipe.zadd(window_key, {f"{now}:{uuid.uuid4().hex[:8]}": now})
    # Set TTL on the key
    pipe.expire(window_key, 120)
    results = await pipe.execute()

    current_count = results[1]  # zcard result
    remaining = max(0, per_minute - current_count - 1)
    reset_ts = int(now) + 60

    if current_count >= per_minute:
        # Over limit — remove the entry we just added
        await r.zremrangebyscore(window_key, now, now + 1)

        logger.info(
            "rate_limit_exceeded",
            org_id=str(principal.org_id),
            principal_id=str(principal.principal_id),
            product=product_code,
            limit=per_minute,
            count=current_count,
        )
        return RateLimitResult(
            allowed=False,
            limit=per_minute,
            remaining=0,
            reset=reset_ts,
            retry_after=max(1, 60 - int(now - window_start)),
        )

    return RateLimitResult(
        allowed=True,
        limit=per_minute,
        remaining=remaining,
        reset=reset_ts,
    )
