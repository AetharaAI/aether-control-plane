"""
Metering Service — emit usage events to Redis Stream for async persistence.
"""

import json
import uuid
from datetime import datetime, timezone

from apps.gateway.config import get_settings
from apps.gateway.redis_client import get_redis
from apps.gateway.schemas.common import PrincipalContext

import structlog

logger = structlog.get_logger()


async def emit_usage_event(
    request_id: str,
    principal: PrincipalContext,
    product_code: str,
    route_path: str,
    method: str,
    status_code: int,
    latency_ms: float,
    bytes_in: int,
    bytes_out: int,
    downstream_units: dict,
    upstream: str | None = None,
    trace_id: str | None = None,
):
    """
    Emit a usage event to the Redis Stream.
    Worker picks it up and persists to Postgres.
    """
    settings = get_settings()

    # Merge gateway-measured units with downstream-reported units
    units = {
        "requests": 1,
        "latency_ms": round(latency_ms, 1),
        "bytes_in": bytes_in,
        "bytes_out": bytes_out,
    }
    units.update(downstream_units)  # downstream wins on conflicts

    event = {
        "event_id": str(uuid.uuid4()),
        "ts": datetime.now(timezone.utc).isoformat(),
        "request_id": request_id,
        "trace_id": trace_id or "",
        "org_id": str(principal.org_id),
        "project_id": str(principal.project_id) if principal.project_id else "",
        "principal_id": str(principal.principal_id),
        "api_key_id": str(principal.api_key_id) if principal.api_key_id else "",
        "product_code": product_code,
        "route_path": route_path,
        "method": method,
        "status_code": str(status_code),
        "units": json.dumps(units),
        "upstream": upstream or "",
    }

    try:
        r = await get_redis()
        await r.xadd(settings.metering_stream_key, event, maxlen=100000)
    except Exception as e:
        # Metering failure should NOT block the request
        logger.error("metering_emit_failed", error=str(e), request_id=request_id)
