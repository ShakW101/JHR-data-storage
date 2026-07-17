"""add ai prompt custom instructions settings

Revision ID: 202607170001
Revises: 202607160003
Create Date: 2026-07-17 00:00:00.000000
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = "202607170001"
down_revision: str | None = "202607160003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "ai_prompt_settings",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("custom_instructions", sa.Text(), nullable=True),
        sa.Column("custom_instructions_enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("custom_instructions_revision", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("custom_instructions_sha256", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint(
            "custom_instructions_enabled = false OR "
            "(custom_instructions IS NOT NULL AND length(btrim(custom_instructions)) > 0)",
            name="ck_ai_prompt_custom_instructions_enabled_nonblank",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.execute(
        "insert into ai_prompt_settings "
        "(id, custom_instructions, custom_instructions_enabled, custom_instructions_revision) "
        "values (1, null, false, 1)"
    )


def downgrade() -> None:
    op.drop_table("ai_prompt_settings")
