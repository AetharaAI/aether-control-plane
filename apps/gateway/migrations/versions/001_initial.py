"""Initial schema — all ACP tables

Revision ID: 001_initial
Revises: None
Create Date: 2026-03-05
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "001_initial"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # --- Orgs ---
    op.create_table(
        "orgs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("display_name", sa.String(255), nullable=True),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name"),
    )

    # --- Projects ---
    op.create_table(
        "projects",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("product_code", sa.String(64), nullable=True),
        sa.Column("environment", sa.String(32), server_default="prod", nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["org_id"], ["orgs.id"]),
    )
    op.create_index("ix_projects_org_id", "projects", ["org_id"])

    # --- Principals ---
    op.execute("CREATE TYPE principal_type AS ENUM ('user', 'service', 'agent')")
    op.create_table(
        "principals",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("passport_sub", sa.String(255), nullable=True),
        sa.Column("type", postgresql.ENUM("user", "service", "agent", name="principal_type", create_type=False), nullable=False, server_default="user"),
        sa.Column("display_name", sa.String(255), nullable=True),
        sa.Column("email", sa.String(255), nullable=True),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["org_id"], ["orgs.id"]),
        sa.UniqueConstraint("passport_sub"),
    )
    op.create_index("ix_principals_org_id", "principals", ["org_id"])
    op.create_index("ix_principals_passport_sub", "principals", ["passport_sub"])

    # --- API Keys ---
    op.create_table(
        "api_keys",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("project_id", sa.Uuid(), nullable=True),
        sa.Column("principal_id", sa.Uuid(), nullable=False),
        sa.Column("key_hash", sa.Text(), nullable=False),
        sa.Column("key_prefix", sa.String(16), nullable=False),
        sa.Column("key_last4", sa.String(4), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("scopes", postgresql.JSON(), nullable=True),
        sa.Column("product_code", sa.String(64), nullable=True),
        sa.Column("ip_allowlist", postgresql.JSON(), nullable=True),
        sa.Column("rate_limit_override", postgresql.JSON(), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("grace_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["org_id"], ["orgs.id"]),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"]),
        sa.ForeignKeyConstraint(["principal_id"], ["principals.id"]),
    )
    op.create_index("ix_api_keys_org_id", "api_keys", ["org_id"])
    op.create_index("ix_api_keys_principal_id", "api_keys", ["principal_id"])

    # --- Entitlements ---
    op.create_table(
        "entitlements",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("principal_id", sa.Uuid(), nullable=True),
        sa.Column("plan", sa.String(32), nullable=False, server_default="free"),
        sa.Column("roles", postgresql.JSON(), nullable=True),
        sa.Column("features", postgresql.JSON(), nullable=True),
        sa.Column("limits_override", postgresql.JSON(), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["org_id"], ["orgs.id"]),
        sa.ForeignKeyConstraint(["principal_id"], ["principals.id"]),
        sa.UniqueConstraint("org_id", "principal_id", name="uq_entitlements_org_principal"),
    )
    op.create_index("ix_entitlements_org_id", "entitlements", ["org_id"])
    op.create_index("ix_entitlements_principal_id", "entitlements", ["principal_id"])

    # --- Routes ---
    op.create_table(
        "routes",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("product_code", sa.String(64), nullable=False),
        sa.Column("path_prefix", sa.String(255), nullable=False),
        sa.Column("upstream_base_url", sa.String(512), nullable=False),
        sa.Column("strip_prefix", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("timeout_ms", sa.Integer(), server_default="60000", nullable=False),
        sa.Column("max_body_bytes", sa.Integer(), server_default="10485760", nullable=False),
        sa.Column("enabled", sa.Boolean(), server_default="true", nullable=False),
        sa.Column("healthcheck_path", sa.String(255), nullable=True),
        sa.Column("healthcheck_method", sa.String(8), server_default="GET", nullable=True),
        sa.Column("metadata", postgresql.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("path_prefix"),
    )
    op.create_index("ix_routes_product_code", "routes", ["product_code"])

    # --- Policies ---
    op.create_table(
        "policies",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("plan_tier", sa.String(32), nullable=False),
        sa.Column("product_code", sa.String(64), nullable=False),
        sa.Column("rate_limit", postgresql.JSON(), nullable=False),
        sa.Column("quota", postgresql.JSON(), nullable=False),
        sa.Column("metering_rules", postgresql.JSON(), nullable=True),
        sa.Column("description", sa.String(512), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("plan_tier", "product_code", name="uq_policy_plan_product"),
    )
    op.create_index("ix_policies_plan_tier", "policies", ["plan_tier"])
    op.create_index("ix_policies_product_code", "policies", ["product_code"])

    # --- Usage Events ---
    op.create_table(
        "usage_events",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("ts", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("request_id", sa.String(64), nullable=False),
        sa.Column("trace_id", sa.String(64), nullable=True),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("project_id", sa.Uuid(), nullable=True),
        sa.Column("principal_id", sa.Uuid(), nullable=False),
        sa.Column("api_key_id", sa.Uuid(), nullable=True),
        sa.Column("product_code", sa.String(64), nullable=False),
        sa.Column("route_path", sa.String(512), nullable=False),
        sa.Column("method", sa.String(8), nullable=False),
        sa.Column("status_code", sa.Integer(), nullable=False),
        sa.Column("units", postgresql.JSON(), nullable=False),
        sa.Column("cost_estimate", sa.Numeric(12, 6), nullable=True),
        sa.Column("upstream", sa.String(255), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_usage_events_ts", "usage_events", ["ts"])
    op.create_index("ix_usage_events_request_id", "usage_events", ["request_id"])
    op.create_index("ix_usage_events_org_ts", "usage_events", ["org_id", "ts"])
    op.create_index("ix_usage_events_product_ts", "usage_events", ["product_code", "ts"])
    op.create_index("ix_usage_events_principal_ts", "usage_events", ["principal_id", "ts"])

    # --- Usage Aggregates Daily ---
    op.create_table(
        "usage_aggregates_daily",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("project_id", sa.Uuid(), nullable=True),
        sa.Column("product_code", sa.String(64), nullable=False),
        sa.Column("units_sum", postgresql.JSON(), nullable=False),
        sa.Column("cost_sum", sa.Numeric(12, 4), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("day", "org_id", "project_id", "product_code", name="uq_usage_agg_day"),
    )
    op.create_index("ix_usage_agg_day", "usage_aggregates_daily", ["day"])
    op.create_index("ix_usage_agg_org_id", "usage_aggregates_daily", ["org_id"])

    # --- Audit Log ---
    op.create_table(
        "audit_log",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("ts", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("principal_id", sa.Uuid(), nullable=False),
        sa.Column("action", sa.String(128), nullable=False),
        sa.Column("target_type", sa.String(64), nullable=False),
        sa.Column("target_id", sa.String(64), nullable=False),
        sa.Column("request_id", sa.String(64), nullable=True),
        sa.Column("meta", postgresql.JSON(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_audit_log_ts", "audit_log", ["ts"])
    op.create_index("ix_audit_log_org_id", "audit_log", ["org_id"])
    op.create_index("ix_audit_log_action", "audit_log", ["action"])

    # --- Stripe Customers (Phase 3, schema ready) ---
    op.create_table(
        "stripe_customers",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("stripe_customer_id", sa.String(255), nullable=False),
        sa.Column("email", sa.String(255), nullable=True),
        sa.Column("status", sa.String(32), server_default="active", nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["org_id"], ["orgs.id"]),
        sa.UniqueConstraint("org_id"),
        sa.UniqueConstraint("stripe_customer_id"),
    )
    op.create_index("ix_stripe_customers_org_id", "stripe_customers", ["org_id"])

    # --- Subscriptions (Phase 3, schema ready) ---
    op.create_table(
        "subscriptions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("stripe_subscription_id", sa.String(255), nullable=False),
        sa.Column("plan", sa.String(32), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("current_period_start", sa.DateTime(timezone=True), nullable=True),
        sa.Column("current_period_end", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["org_id"], ["orgs.id"]),
        sa.UniqueConstraint("stripe_subscription_id"),
    )
    op.create_index("ix_subscriptions_org_id", "subscriptions", ["org_id"])


def downgrade() -> None:
    op.drop_table("subscriptions")
    op.drop_table("stripe_customers")
    op.drop_table("audit_log")
    op.drop_table("usage_aggregates_daily")
    op.drop_table("usage_events")
    op.drop_table("policies")
    op.drop_table("routes")
    op.drop_table("entitlements")
    op.drop_table("api_keys")
    op.drop_table("principals")
    op.drop_table("projects")
    op.drop_table("orgs")
    op.execute("DROP TYPE IF EXISTS principal_type")
