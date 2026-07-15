"""add managed pdf storage metadata

Revision ID: 202607150002
Revises: 202607150001
Create Date: 2026-07-15
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "202607150002"
down_revision: str | None = "202607150001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "app_settings",
        sa.Column("setting_key", sa.String(length=120), nullable=False),
        sa.Column("setting_value", sa.Text(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("setting_key"),
    )
    op.add_column("records", sa.Column("pdf_filename", sa.String(length=260), nullable=True))
    op.add_column("records", sa.Column("pdf_original_filename", sa.String(length=260), nullable=True))
    op.add_column("records", sa.Column("pdf_stored_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("records", sa.Column("pdf_file_size_bytes", sa.Integer(), nullable=True))
    op.add_column("records", sa.Column("pdf_checksum_sha256", sa.String(length=64), nullable=True))
    op.add_column(
        "records",
        sa.Column("pdf_status", sa.String(length=40), nullable=False, server_default="not_selected"),
    )
    op.create_index("ix_records_pdf_status", "records", ["pdf_status"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_records_pdf_status", table_name="records")
    op.drop_column("records", "pdf_status")
    op.drop_column("records", "pdf_checksum_sha256")
    op.drop_column("records", "pdf_file_size_bytes")
    op.drop_column("records", "pdf_stored_at")
    op.drop_column("records", "pdf_original_filename")
    op.drop_column("records", "pdf_filename")
    op.drop_table("app_settings")
