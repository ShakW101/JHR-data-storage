"""remove backup tables

Revision ID: 202607150001
Revises: 202607130004
Create Date: 2026-07-15
"""

from collections.abc import Sequence

from alembic import op

revision: str = "202607150001"
down_revision: str | None = "202607130004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("DROP TABLE IF EXISTS backup_runs")
    op.execute("DROP TABLE IF EXISTS backup_settings")


def downgrade() -> None:
    pass
