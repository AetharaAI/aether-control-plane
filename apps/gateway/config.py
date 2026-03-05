"""
ACP Gateway Configuration
All settings loaded from environment variables. No secrets in code.
"""

from pydantic_settings import BaseSettings
from pydantic import Field
from functools import lru_cache


class Settings(BaseSettings):
    """Central configuration — reads from env vars or .env file."""

    # --- Application ---
    app_name: str = "aether-control-plane"
    app_version: str = "1.0.0"
    debug: bool = False
    host: str = "0.0.0.0"
    port: int = 8080
    log_level: str = "INFO"
    log_format: str = "json"  # "json" or "console"
    node_name: str = "acp-node"

    # --- Database (Postgres) ---
    database_url: str = Field(
        default="postgresql+asyncpg://acp_admin:changeme@localhost:5432/aether_control_plane",
        description="Async Postgres connection string",
    )
    db_pool_min: int = 2
    db_pool_max: int = 20
    db_echo: bool = False

    # --- Redis/Valkey ---
    redis_url: str = Field(
        default="redis://:changeme@localhost:6379/0",
        description="Redis/Valkey connection string",
    )

    # --- Passport (Keycloak) ---
    passport_issuer: str = "https://passport.aetherpro.us/realms/aetherpro"
    passport_jwks_url: str = "https://passport.aetherpro.us/realms/aetherpro/protocol/openid-connect/certs"
    jwt_audience: str = "aether-gateway"
    jwks_cache_ttl_seconds: int = 3600  # 1 hour

    # --- API Keys ---
    api_key_prefix: str = "a3"
    api_key_grace_period_hours: int = 24  # Grace period after key rotation

    # --- Gateway ---
    gateway_secret_key: str = Field(
        default="changeme-generate-a-real-secret",
        description="Used for HMAC operations and internal signing",
    )
    default_proxy_timeout: float = 60.0  # seconds
    max_proxy_timeout: float = 300.0  # 5 min for LLM streaming
    default_body_limit: int = 10 * 1024 * 1024  # 10MB

    # --- Rate Limiting ---
    rate_limit_enabled: bool = True
    rate_limit_cache_ttl: int = 60  # seconds to cache policy lookups

    # --- Metering ---
    metering_stream_key: str = "acp:usage_events"
    metering_consumer_group: str = "acp-workers"
    metering_batch_size: int = 100

    # --- Circuit Breaker ---
    circuit_breaker_failure_threshold: int = 5
    circuit_breaker_recovery_timeout: int = 30  # seconds
    health_check_interval: int = 30  # seconds

    # --- Stripe (Phase 3) ---
    stripe_api_key: str = ""
    stripe_webhook_secret: str = ""

    # --- CORS ---
    cors_origins: list[str] = [
        "https://platform.aetherpro.us",
        "https://operations.aetherpro.us",
        "https://aetherpro.tech",
    ]

    model_config = {
        "env_file": ".env",
        "env_file_encoding": "utf-8",
        "case_sensitive": False,
    }


@lru_cache()
def get_settings() -> Settings:
    """Cached settings singleton."""
    return Settings()
