"""Add AI Provider & Model Hub tables.

Revision ID: 0003_add_ai_provider_hub
Revises: 0002_add_user_password_hash
Create Date: 2026-12-12
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0003_add_ai_provider_hub"
down_revision = "0002_add_user_password_hash"
branch_labels = None
depends_on = None

JSON_TYPE = sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")


def upgrade() -> None:
    op.create_table(
        "ai_provider_connections",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("provider_id", sa.String(length=32), nullable=False),
        sa.Column("display_name", sa.String(length=128), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("last_validated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("metadata", JSON_TYPE, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "provider_id", name="uq_ai_provider_conn_user_provider"),
    )
    op.create_index("ix_ai_provider_conn_user_status", "ai_provider_connections", ["user_id", "status"])

    op.create_table(
        "ai_credentials",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("connection_id", sa.UUID(), nullable=False),
        sa.Column("ciphertext", sa.Text(), nullable=False),
        sa.Column("nonce", sa.String(length=64), nullable=False),
        sa.Column("wrapped_dek", sa.Text(), nullable=False),
        sa.Column("algorithm", sa.String(length=64), nullable=False),
        sa.Column("key_version", sa.Integer(), nullable=False),
        sa.Column("key_id", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("rotated_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["connection_id"], ["ai_provider_connections.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("connection_id"),
    )

    op.create_table(
        "ai_model_catalog",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("provider_id", sa.String(length=32), nullable=False),
        sa.Column("model_id", sa.String(length=255), nullable=False),
        sa.Column("display_name", sa.String(length=255), nullable=False),
        sa.Column("model_organization", sa.String(length=128), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("context_window", sa.Integer(), nullable=True),
        sa.Column("maximum_output_tokens", sa.Integer(), nullable=True),
        sa.Column("capabilities", JSON_TYPE, nullable=False),
        sa.Column("input_modalities", JSON_TYPE, nullable=False),
        sa.Column("output_modalities", JSON_TYPE, nullable=False),
        sa.Column("pricing", JSON_TYPE, nullable=False),
        sa.Column("free_status", sa.String(length=48), nullable=False),
        sa.Column("lifecycle", sa.String(length=32), nullable=False),
        sa.Column("availability", sa.String(length=32), nullable=False),
        sa.Column("raw_metadata", JSON_TYPE, nullable=False),
        sa.Column("catalogue_source", sa.String(length=64), nullable=False),
        sa.Column("last_refreshed_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("provider_id", "model_id", name="uq_ai_model_catalog_provider_model"),
    )
    op.create_index("ix_ai_model_catalog_provider_free", "ai_model_catalog", ["provider_id", "free_status"])

    op.create_table(
        "ai_model_preferences",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("scope", sa.String(length=32), nullable=False),
        sa.Column("task_id", sa.String(length=64), nullable=False),
        sa.Column("provider_id", sa.String(length=32), nullable=True),
        sa.Column("model_id", sa.String(length=255), nullable=True),
        sa.Column("selection_mode", sa.String(length=32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "scope", "task_id", name="uq_ai_model_pref_user_scope_task"),
    )

    op.create_table(
        "ai_routing_preferences",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("routing_mode", sa.String(length=32), nullable=False),
        sa.Column("fallback_policy", sa.String(length=32), nullable=False),
        sa.Column("provider_priority", JSON_TYPE, nullable=False),
        sa.Column("prefer_free", sa.Boolean(), nullable=False),
        sa.Column("allow_paid", sa.Boolean(), nullable=False),
        sa.Column("unknown_price_policy", sa.String(length=32), nullable=False),
        sa.Column("max_estimated_cost_usd", sa.Float(), nullable=True),
        sa.Column("automatic_selection_enabled", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id"),
    )

    op.create_table(
        "ai_usage_events",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("request_id", sa.String(length=64), nullable=False),
        sa.Column("task_id", sa.String(length=64), nullable=False),
        sa.Column("provider_id", sa.String(length=32), nullable=False),
        sa.Column("model_id", sa.String(length=255), nullable=False),
        sa.Column("input_tokens", sa.Integer(), nullable=True),
        sa.Column("output_tokens", sa.Integer(), nullable=True),
        sa.Column("total_tokens", sa.Integer(), nullable=True),
        sa.Column("estimated_cost_usd", sa.Float(), nullable=True),
        sa.Column("provider_reported_cost_usd", sa.Float(), nullable=True),
        sa.Column("currency", sa.String(length=8), nullable=False),
        sa.Column("cost_source", sa.String(length=32), nullable=False),
        sa.Column("duration_ms", sa.Float(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("retry_count", sa.Integer(), nullable=False),
        sa.Column("fallback_used", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_ai_usage_events_user_created", "ai_usage_events", ["user_id", "created_at"])

    op.create_table(
        "ai_audit_events",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("event_type", sa.String(length=64), nullable=False),
        sa.Column("provider_id", sa.String(length=32), nullable=True),
        sa.Column("connection_id", sa.UUID(), nullable=True),
        sa.Column("details", JSON_TYPE, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_ai_audit_events_user_created", "ai_audit_events", ["user_id", "created_at"])


def downgrade() -> None:
    op.drop_index("ix_ai_audit_events_user_created", table_name="ai_audit_events")
    op.drop_table("ai_audit_events")
    op.drop_index("ix_ai_usage_events_user_created", table_name="ai_usage_events")
    op.drop_table("ai_usage_events")
    op.drop_table("ai_routing_preferences")
    op.drop_table("ai_model_preferences")
    op.drop_index("ix_ai_model_catalog_provider_free", table_name="ai_model_catalog")
    op.drop_table("ai_model_catalog")
    op.drop_table("ai_credentials")
    op.drop_index("ix_ai_provider_conn_user_status", table_name="ai_provider_connections")
    op.drop_table("ai_provider_connections")
