"""add metadata audit log

Revision ID: 202607130001
Revises: 202607120001
Create Date: 2026-07-13
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "202607130001"
down_revision: str | None = "202607120001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "metadata_change_log",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("entity_type", sa.String(length=80), nullable=False),
        sa.Column("entity_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("entity_key", sa.String(length=240), nullable=True),
        sa.Column("action", sa.String(length=80), nullable=False),
        sa.Column("old_value_json", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("new_value_json", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("changed_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("changed_by", sa.String(length=160), nullable=True),
        sa.Column("change_source", sa.String(length=80), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_metadata_change_log_action"), "metadata_change_log", ["action"], unique=False)
    op.create_index(op.f("ix_metadata_change_log_entity_id"), "metadata_change_log", ["entity_id"], unique=False)
    op.create_index(op.f("ix_metadata_change_log_entity_key"), "metadata_change_log", ["entity_key"], unique=False)
    op.create_index(op.f("ix_metadata_change_log_entity_type"), "metadata_change_log", ["entity_type"], unique=False)
    op.create_index(
        "ix_record_value_options_field_option_id",
        "record_value_options",
        ["field_option_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_record_value_options_field_option_id", table_name="record_value_options")
    op.drop_index(op.f("ix_metadata_change_log_entity_type"), table_name="metadata_change_log")
    op.drop_index(op.f("ix_metadata_change_log_entity_key"), table_name="metadata_change_log")
    op.drop_index(op.f("ix_metadata_change_log_entity_id"), table_name="metadata_change_log")
    op.drop_index(op.f("ix_metadata_change_log_action"), table_name="metadata_change_log")
    op.drop_table("metadata_change_log")
