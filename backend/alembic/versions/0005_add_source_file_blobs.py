"""Add source_file_blobs table for PostgreSQL BYTEA file storage.

Revision ID: 0005_add_source_file_blobs
Revises: 0004_add_analysis_jobs
Create Date: 2026-12-13
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "0005_add_source_file_blobs"
down_revision = "0004_add_analysis_jobs"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "source_file_blobs",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("source_id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("content", sa.LargeBinary(), nullable=False),
        sa.Column("mime_type", sa.String(length=128), nullable=False),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("content_version", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["source_id"], ["source_records.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("source_id", name="uq_source_file_blobs_source_id"),
    )
    op.create_index("ix_source_file_blobs_source_id", "source_file_blobs", ["source_id"])
    op.create_index("ix_source_file_blobs_user_id", "source_file_blobs", ["user_id"])
    op.create_index("ix_source_file_blobs_user_source", "source_file_blobs", ["user_id", "source_id"])


def downgrade() -> None:
    op.drop_index("ix_source_file_blobs_user_source", table_name="source_file_blobs")
    op.drop_index("ix_source_file_blobs_user_id", table_name="source_file_blobs")
    op.drop_index("ix_source_file_blobs_source_id", table_name="source_file_blobs")
    op.drop_table("source_file_blobs")
