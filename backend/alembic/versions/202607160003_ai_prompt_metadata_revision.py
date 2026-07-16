"""add ai prompt metadata revision state

Revision ID: 202607160003
Revises: 202607160002
Create Date: 2026-07-16
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "202607160003"
down_revision: str | None = "202607160002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "metadata_state",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("metadata_revision", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.execute("insert into metadata_state (id, metadata_revision) values (1, 1)")


def downgrade() -> None:
    op.drop_table("metadata_state")
