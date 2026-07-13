"""initial metadata driven eav schema

Revision ID: 202607120001
Revises:
Create Date: 2026-07-12
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "202607120001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "field_groups",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("group_key", sa.String(length=120), nullable=False),
        sa.Column("display_name", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("display_order", sa.Integer(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_field_groups_group_key"), "field_groups", ["group_key"], unique=True)

    op.create_table(
        "field_types",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("type_key", sa.String(length=80), nullable=False),
        sa.Column("display_name", sa.String(length=160), nullable=False),
        sa.Column("storage_kind", sa.String(length=40), nullable=False),
        sa.Column("supports_options", sa.Boolean(), nullable=False),
        sa.Column("supports_min_max", sa.Boolean(), nullable=False),
        sa.Column("supports_decimal_places", sa.Boolean(), nullable=False),
        sa.Column("supports_multiple_values", sa.Boolean(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_field_types_type_key"), "field_types", ["type_key"], unique=True)

    op.create_table(
        "records",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("record_identifier", sa.String(length=80), nullable=False),
        sa.Column("pdf_path", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("is_deleted", sa.Boolean(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("record_identifier"),
    )
    op.create_index(op.f("ix_records_is_deleted"), "records", ["is_deleted"], unique=False)
    op.create_index(op.f("ix_records_record_identifier"), "records", ["record_identifier"], unique=True)

    op.create_table(
        "field_definitions",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("field_key", sa.String(length=160), nullable=False),
        sa.Column("display_name", sa.String(length=240), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("source_column_name", sa.String(length=240), nullable=True),
        sa.Column("field_type_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("field_group_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("is_required", sa.Boolean(), nullable=False),
        sa.Column("allow_null", sa.Boolean(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("display_order", sa.Integer(), nullable=False),
        sa.Column("default_value", sa.Text(), nullable=True),
        sa.Column("minimum_value", sa.Numeric(), nullable=True),
        sa.Column("maximum_value", sa.Numeric(), nullable=True),
        sa.Column("decimal_places", sa.Integer(), nullable=True),
        sa.Column("unit", sa.String(length=80), nullable=True),
        sa.Column("placeholder", sa.String(length=240), nullable=True),
        sa.Column("help_text", sa.Text(), nullable=True),
        sa.Column("is_unique", sa.Boolean(), nullable=False),
        sa.Column("show_in_table", sa.Boolean(), nullable=False),
        sa.Column("is_searchable", sa.Boolean(), nullable=False),
        sa.Column("is_filterable", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["field_group_id"], ["field_groups.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["field_type_id"], ["field_types.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("field_key", name="uq_field_definitions_field_key"),
    )
    op.create_index(op.f("ix_field_definitions_field_key"), "field_definitions", ["field_key"], unique=False)

    op.create_table(
        "field_options",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("field_definition_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("option_value", sa.String(length=240), nullable=False),
        sa.Column("display_label", sa.String(length=240), nullable=False),
        sa.Column("display_order", sa.Integer(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["field_definition_id"], ["field_definitions.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("field_definition_id", "option_value", name="uq_field_option_value_per_field"),
    )
    op.create_index(op.f("ix_field_options_field_definition_id"), "field_options", ["field_definition_id"], unique=False)

    op.create_table(
        "record_change_log",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("record_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("field_definition_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("action", sa.String(length=80), nullable=False),
        sa.Column("old_value_json", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("new_value_json", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("changed_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("changed_by", sa.String(length=160), nullable=True),
        sa.Column("change_source", sa.String(length=80), nullable=False),
        sa.ForeignKeyConstraint(["field_definition_id"], ["field_definitions.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["record_id"], ["records.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_record_change_log_action"), "record_change_log", ["action"], unique=False)
    op.create_index(op.f("ix_record_change_log_record_id"), "record_change_log", ["record_id"], unique=False)

    op.create_table(
        "record_values",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("record_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("field_definition_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("text_value", sa.Text(), nullable=True),
        sa.Column("integer_value", sa.Integer(), nullable=True),
        sa.Column("decimal_value", sa.Numeric(), nullable=True),
        sa.Column("boolean_value", sa.Boolean(), nullable=True),
        sa.Column("date_value", sa.Date(), nullable=True),
        sa.Column("single_option_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["field_definition_id"], ["field_definitions.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["record_id"], ["records.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["single_option_id"], ["field_options.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("record_id", "field_definition_id", name="uq_record_value_record_field"),
    )
    op.create_index(op.f("ix_record_values_field_definition_id"), "record_values", ["field_definition_id"], unique=False)
    op.create_index(op.f("ix_record_values_record_id"), "record_values", ["record_id"], unique=False)

    op.create_table(
        "record_value_options",
        sa.Column("record_value_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("field_option_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.ForeignKeyConstraint(["field_option_id"], ["field_options.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["record_value_id"], ["record_values.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("record_value_id", "field_option_id"),
        sa.UniqueConstraint("record_value_id", "field_option_id", name="uq_record_value_option"),
    )


def downgrade() -> None:
    op.drop_table("record_value_options")
    op.drop_index(op.f("ix_record_values_record_id"), table_name="record_values")
    op.drop_index(op.f("ix_record_values_field_definition_id"), table_name="record_values")
    op.drop_table("record_values")
    op.drop_index(op.f("ix_record_change_log_record_id"), table_name="record_change_log")
    op.drop_index(op.f("ix_record_change_log_action"), table_name="record_change_log")
    op.drop_table("record_change_log")
    op.drop_index(op.f("ix_field_options_field_definition_id"), table_name="field_options")
    op.drop_table("field_options")
    op.drop_index(op.f("ix_field_definitions_field_key"), table_name="field_definitions")
    op.drop_table("field_definitions")
    op.drop_index(op.f("ix_records_record_identifier"), table_name="records")
    op.drop_index(op.f("ix_records_is_deleted"), table_name="records")
    op.drop_table("records")
    op.drop_index(op.f("ix_field_types_type_key"), table_name="field_types")
    op.drop_table("field_types")
    op.drop_index(op.f("ix_field_groups_group_key"), table_name="field_groups")
    op.drop_table("field_groups")
