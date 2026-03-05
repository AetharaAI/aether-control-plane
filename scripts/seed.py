"""
Seed Script — creates initial org, principal, routes, policies, and a superadmin key.
Run once after first migration: python scripts/seed.py

WARNING: This will print your first API key plaintext to stdout. Save it.
"""

import asyncio
import os
import sys
import uuid

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker
from apps.gateway.database import Base
from apps.gateway.models import *
from apps.gateway.models.org import Org
from apps.gateway.models.principal import Principal, PrincipalType
from apps.gateway.models.route import Route
from apps.gateway.models.policy import Policy
from apps.gateway.models.entitlement import Entitlement
from apps.gateway.services.key_service import create_key
from apps.gateway.schemas.keys import KeyCreateRequest


# ============================================================
# EDIT THESE VALUES
# ============================================================
ORG_NAME = "aetherpro-technologies"
ORG_DISPLAY_NAME = "AetherPro Technologies LLC"
PRINCIPAL_DISPLAY_NAME = "Cory Gibson"
PRINCIPAL_EMAIL = ""  # Fill in your email if you want
PRINCIPAL_PASSPORT_SUB = ""  # Fill in your Passport subject ID after first login
# ============================================================


async def seed():
    db_url = os.getenv(
        "DATABASE_URL",
        "postgresql+asyncpg://acp_admin:changeme@localhost:5432/aether_control_plane",
    )
    engine = create_async_engine(db_url)
    session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async with session_factory() as db:
        # --- Org ---
        org = Org(
            name=ORG_NAME,
            display_name=ORG_DISPLAY_NAME,
        )
        db.add(org)
        await db.flush()
        print(f"[SEED] Org created: {org.id} ({org.name})")

        # --- Principal (you) ---
        principal = Principal(
            org_id=org.id,
            passport_sub=PRINCIPAL_PASSPORT_SUB or None,
            type=PrincipalType.user,
            display_name=PRINCIPAL_DISPLAY_NAME,
            email=PRINCIPAL_EMAIL or None,
        )
        db.add(principal)
        await db.flush()
        print(f"[SEED] Principal created: {principal.id} ({principal.display_name})")

        # --- Entitlement (you get enterprise) ---
        ent = Entitlement(
            org_id=org.id,
            principal_id=principal.id,
            plan="enterprise",
            roles=["owner", "admin", "ProAudio"],
            features={"asr": True, "tts": True, "llm": True, "embed": True, "perception": True},
        )
        db.add(ent)
        print(f"[SEED] Entitlement created: enterprise plan")

        # --- Routes (your existing services) ---
        routes_data = [
            {
                "product_code": "embed",
                "path_prefix": "/v1/embed",
                "upstream_base_url": "https://embed.aetherpro.us",
                "strip_prefix": True,
                "timeout_ms": 30000,
                "healthcheck_path": None,
            },
            {
                "product_code": "asr",
                "path_prefix": "/v1/asr",
                "upstream_base_url": "https://asr.aetherpro.us",
                "strip_prefix": True,
                "timeout_ms": 120000,
                "healthcheck_path": None,
            },
            {
                "product_code": "tts",
                "path_prefix": "/v1/tts",
                "upstream_base_url": "https://tts.aetherpro.us",
                "strip_prefix": True,
                "timeout_ms": 120000,
                "healthcheck_path": None,
            },
            {
                "product_code": "llm",
                "path_prefix": "/v1/llm",
                "upstream_base_url": "https://api.aetherpro.tech",
                "strip_prefix": True,
                "timeout_ms": 300000,  # 5 min for LLM streaming
                "healthcheck_path": "/health",
            },
            {
                "product_code": "llm-blackbox",
                "path_prefix": "/v1/llm-blackbox",
                "upstream_base_url": "https://api.blackboxaudio.tech",
                "strip_prefix": True,
                "timeout_ms": 300000,
                "healthcheck_path": "/health",
            },
            {
                "product_code": "perception",
                "path_prefix": "/v1/perception",
                "upstream_base_url": "https://perception.aetherpro.us",
                "strip_prefix": True,
                "timeout_ms": 60000,
                "healthcheck_path": None,
            },
            {
                "product_code": "agentforge",
                "path_prefix": "/v1/agentforge",
                "upstream_base_url": "https://api.aetheragentforge.org",
                "strip_prefix": True,
                "timeout_ms": 60000,
                "healthcheck_path": None,
            },
        ]

        for rd in routes_data:
            route = Route(**rd)
            db.add(route)
            print(f"[SEED] Route: {rd['path_prefix']} → {rd['upstream_base_url']}")

        # --- Policies (rate limits per tier) ---
        policies_data = [
            # Free tier
            {"plan_tier": "free", "product_code": "embed", "rate_limit": {"per_minute": 60}, "quota": {"daily": {"requests": 10000}}},
            {"plan_tier": "free", "product_code": "asr", "rate_limit": {"per_minute": 10}, "quota": {"daily": {"audio_seconds": 1800, "requests": 100}}},
            {"plan_tier": "free", "product_code": "tts", "rate_limit": {"per_minute": 10}, "quota": {"daily": {"audio_seconds": 1800, "requests": 100}}},
            {"plan_tier": "free", "product_code": "llm", "rate_limit": {"per_minute": 20}, "quota": {"daily": {"tokens_in": 100000, "tokens_out": 50000, "requests": 500}}},
            {"plan_tier": "free", "product_code": "perception", "rate_limit": {"per_minute": 30}, "quota": {"daily": {"requests": 500}}},
            # Pro tier
            {"plan_tier": "pro", "product_code": "embed", "rate_limit": {"per_minute": 300}, "quota": {"daily": {"requests": 100000}}},
            {"plan_tier": "pro", "product_code": "asr", "rate_limit": {"per_minute": 120}, "quota": {"daily": {"audio_seconds": 36000, "requests": 5000}}},
            {"plan_tier": "pro", "product_code": "tts", "rate_limit": {"per_minute": 120}, "quota": {"daily": {"audio_seconds": 36000, "requests": 5000}}},
            {"plan_tier": "pro", "product_code": "llm", "rate_limit": {"per_minute": 120}, "quota": {"daily": {"tokens_in": 1000000, "tokens_out": 500000, "requests": 10000}}},
            {"plan_tier": "pro", "product_code": "perception", "rate_limit": {"per_minute": 120}, "quota": {"daily": {"requests": 10000}}},
            # Enterprise tier (effectively unlimited for org-level overrides)
            {"plan_tier": "enterprise", "product_code": "embed", "rate_limit": {"per_minute": 1000}, "quota": {"daily": {"requests": 999999}}},
            {"plan_tier": "enterprise", "product_code": "asr", "rate_limit": {"per_minute": 500}, "quota": {"daily": {"audio_seconds": 999999, "requests": 999999}}},
            {"plan_tier": "enterprise", "product_code": "tts", "rate_limit": {"per_minute": 500}, "quota": {"daily": {"audio_seconds": 999999, "requests": 999999}}},
            {"plan_tier": "enterprise", "product_code": "llm", "rate_limit": {"per_minute": 500}, "quota": {"daily": {"tokens_in": 9999999, "tokens_out": 9999999, "requests": 999999}}},
            {"plan_tier": "enterprise", "product_code": "perception", "rate_limit": {"per_minute": 500}, "quota": {"daily": {"requests": 999999}}},
        ]

        for pd in policies_data:
            policy = Policy(**pd)
            db.add(policy)
        print(f"[SEED] {len(policies_data)} policies created (free/pro/enterprise)")

        await db.commit()

        # --- Create your first superadmin API key ---
        print("\n" + "=" * 60)
        print("CREATING SUPERADMIN API KEY")
        print("=" * 60)

        key_request = KeyCreateRequest(
            name="superadmin-key",
            org_id=org.id,
            scopes=["gateway.admin"],
        )
        key_result = await create_key(db, key_request, principal.id)
        await db.commit()

        print(f"\n  Key ID:   {key_result.id}")
        print(f"  Key Name: {key_result.name}")
        print(f"  API Key:  {key_result.key}")
        print(f"\n  ⚠️  SAVE THIS KEY NOW — it will NEVER be shown again.")
        print("=" * 60)

    await engine.dispose()
    print("\n[SEED] Done.")


if __name__ == "__main__":
    asyncio.run(seed())
