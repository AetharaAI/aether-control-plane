"""
Usage Event Worker — consumes from Redis Stream, persists to Postgres.
Run as a separate process or inside the gateway container.
"""

import asyncio
import json
import uuid
from datetime import datetime, date, timezone

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker

from apps.gateway.config import get_settings
from apps.gateway.models.usage_event import UsageEvent
from apps.gateway.models.usage_aggregate import UsageAggregateDaily
from apps.gateway.database import Base

import redis.asyncio as redis
import structlog

logger = structlog.get_logger()


async def run_worker():
    """Main worker loop — consumes usage events from Redis Stream."""
    settings = get_settings()

    # Set up DB connection
    engine = create_async_engine(settings.database_url, pool_size=5)
    session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    # Set up Redis
    r = redis.from_url(settings.redis_url, decode_responses=True)

    stream_key = settings.metering_stream_key
    group_name = settings.metering_consumer_group
    consumer_name = f"worker-{settings.node_name}"

    # Create consumer group if it doesn't exist
    try:
        await r.xgroup_create(stream_key, group_name, id="0", mkstream=True)
        logger.info("consumer_group_created", group=group_name, stream=stream_key)
    except redis.ResponseError as e:
        if "BUSYGROUP" not in str(e):
            raise
        # Group already exists — that's fine

    logger.info("worker_started", consumer=consumer_name, stream=stream_key, group=group_name)

    while True:
        try:
            # Read batch from stream
            messages = await r.xreadgroup(
                groupname=group_name,
                consumername=consumer_name,
                streams={stream_key: ">"},
                count=settings.metering_batch_size,
                block=5000,  # Block for 5s if no messages
            )

            if not messages:
                continue

            for stream, entries in messages:
                async with session_factory() as db:
                    for msg_id, data in entries:
                        try:
                            await _process_event(db, data)
                            await r.xack(stream_key, group_name, msg_id)
                        except Exception as e:
                            logger.error("event_process_failed", msg_id=msg_id, error=str(e))

                    await db.commit()

        except Exception as e:
            logger.error("worker_error", error=str(e))
            await asyncio.sleep(5)  # Back off on error


async def _process_event(db: AsyncSession, data: dict):
    """Process a single usage event from the stream."""
    units = json.loads(data.get("units", "{}"))

    event = UsageEvent(
        id=uuid.UUID(data["event_id"]),
        ts=datetime.fromisoformat(data["ts"]),
        request_id=data["request_id"],
        trace_id=data.get("trace_id") or None,
        org_id=uuid.UUID(data["org_id"]),
        project_id=uuid.UUID(data["project_id"]) if data.get("project_id") else None,
        principal_id=uuid.UUID(data["principal_id"]),
        api_key_id=uuid.UUID(data["api_key_id"]) if data.get("api_key_id") else None,
        product_code=data["product_code"],
        route_path=data["route_path"],
        method=data["method"],
        status_code=int(data["status_code"]),
        units=units,
        upstream=data.get("upstream") or None,
    )
    db.add(event)

    # Update daily aggregate
    day = event.ts.date()
    await _update_aggregate(db, day, event)


async def _update_aggregate(db: AsyncSession, day: date, event: UsageEvent):
    """Upsert daily usage aggregate."""
    # Use raw SQL for upsert (ON CONFLICT)
    await db.execute(
        text("""
            INSERT INTO usage_aggregates_daily (id, day, org_id, project_id, product_code, units_sum, cost_sum)
            VALUES (:id, :day, :org_id, :project_id, :product_code, :units, 0)
            ON CONFLICT ON CONSTRAINT uq_usage_agg_day
            DO UPDATE SET
                units_sum = (
                    SELECT jsonb_object_agg(
                        key,
                        COALESCE((usage_aggregates_daily.units_sum->>key)::numeric, 0) +
                        COALESCE((excluded.units_sum->>key)::numeric, 0)
                    )
                    FROM jsonb_each_text(excluded.units_sum)
                )
        """),
        {
            "id": str(uuid.uuid4()),
            "day": day,
            "org_id": str(event.org_id),
            "project_id": str(event.project_id) if event.project_id else None,
            "product_code": event.product_code,
            "units": json.dumps(event.units),
        },
    )


if __name__ == "__main__":
    asyncio.run(run_worker())
