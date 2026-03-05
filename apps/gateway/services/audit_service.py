"""
Audit Service — write audit logs for sensitive operations.
"""

import uuid
from datetime import datetime, timezone

from sqlalchemy.ext.asyncio import AsyncSession

from apps.gateway.models.audit_log import AuditLog

import structlog

logger = structlog.get_logger()


async def log_audit(
    db: AsyncSession,
    org_id: uuid.UUID,
    principal_id: uuid.UUID,
    action: str,
    target_type: str,
    target_id: str,
    request_id: str | None = None,
    meta: dict | None = None,
):
    """Write an audit log entry."""
    entry = AuditLog(
        org_id=org_id,
        principal_id=principal_id,
        action=action,
        target_type=target_type,
        target_id=str(target_id),
        request_id=request_id,
        meta=meta,
    )
    db.add(entry)
    logger.info(
        "audit_log",
        action=action,
        target_type=target_type,
        target_id=str(target_id),
        org_id=str(org_id),
    )
