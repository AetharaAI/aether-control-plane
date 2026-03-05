"""
Aether Control Plane — Gateway API
Main FastAPI application entry point.
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from apps.gateway.config import get_settings
from apps.gateway.database import init_db, close_db
from apps.gateway.redis_client import init_redis, close_redis
from apps.gateway.services.proxy_service import close_client
from apps.gateway.middleware.request_id import RequestIdMiddleware
from apps.gateway.api.health import router as health_router
from apps.gateway.api.keys import router as keys_router
from apps.gateway.api.routes_admin import router as routes_router
from apps.gateway.api.proxy import router as proxy_router

import structlog

logger = structlog.get_logger()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup and shutdown logic."""
    settings = get_settings()
    logger.info("starting", app=settings.app_name, version=settings.app_version, node=settings.node_name)

    # Startup
    await init_db()
    logger.info("postgres_connected")

    await init_redis()
    logger.info("redis_connected")

    yield

    # Shutdown
    await close_client()
    await close_redis()
    await close_db()
    logger.info("shutdown_complete")


def create_app() -> FastAPI:
    settings = get_settings()

    app = FastAPI(
        title="Aether Control Plane",
        description="Passport-native API Control Plane for AetherPro Technologies",
        version=settings.app_version,
        docs_url="/docs" if settings.debug else None,
        redoc_url="/redoc" if settings.debug else None,
        lifespan=lifespan,
    )

    # --- Middleware (order matters: outermost first) ---
    app.add_middleware(RequestIdMiddleware)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=[
            "X-Request-Id",
            "X-RateLimit-Limit",
            "X-RateLimit-Remaining",
            "X-RateLimit-Reset",
            "X-Gateway-Latency-Ms",
        ],
    )

    # --- Routers ---
    app.include_router(health_router)
    app.include_router(keys_router)
    app.include_router(routes_router)
    app.include_router(proxy_router)

    return app


# Module-level app for uvicorn
app = create_app()
