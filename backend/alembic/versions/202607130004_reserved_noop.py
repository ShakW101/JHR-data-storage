"""reserved no-op revision

Revision ID: 202607130004
Revises: 202607130003
Create Date: 2026-07-13

This revision number was previously used during local development for a removed
experimental backup feature. The revision is intentionally retained as a no-op
so databases that already reached this revision can continue forward without
breaking Alembic history.
"""

from collections.abc import Sequence

revision: str = "202607130004"
down_revision: str | None = "202607130003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
