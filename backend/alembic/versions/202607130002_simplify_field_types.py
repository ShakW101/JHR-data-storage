"""simplify field types to five user-facing types

Revision ID: 202607130002
Revises: 202607130001
Create Date: 2026-07-13
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "202607130002"
down_revision: str | None = "202607130001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SUPPORTED_TYPES = [
    ("text", "Text", "text", False, False, False, False),
    ("number", "Number", "number", False, True, True, False),
    ("date", "Date", "date", False, False, False, False),
    ("category", "Category", "category", True, False, False, False),
    ("boolean", "True/False", "boolean", False, False, False, False),
]

TYPE_MAPPING = {
    "short_text": "text",
    "long_text": "text",
    "year_text": "text",
    "year_like_text": "text",
    "file_path": "text",
    "integer": "number",
    "decimal": "number",
    "duration": "number",
    "single_category": "category",
    "multiple_category": "category",
    "boolean": "boolean",
    "date": "date",
}
TEXT_CATEGORY_FIELD_KEYS = {"country"}


def upgrade() -> None:
    op.add_column("record_values", sa.Column("number_value", sa.Numeric(), nullable=True))
    op.execute("update record_values set number_value = integer_value where integer_value is not null")
    op.execute("update record_values set number_value = decimal_value where decimal_value is not null")

    conn = op.get_bind()
    type_ids: dict[str, str] = {}
    for type_key, display_name, storage_kind, options, minmax, decimals, multiple in SUPPORTED_TYPES:
        existing = conn.execute(
            sa.text("select id from field_types where type_key = :type_key"), {"type_key": type_key}
        ).scalar()
        if existing is None:
            existing = conn.execute(
                sa.text(
                    """
                    insert into field_types (
                        id, type_key, display_name, storage_kind, supports_options,
                        supports_min_max, supports_decimal_places, supports_multiple_values, is_active
                    )
                    values (
                        gen_random_uuid(), :type_key, :display_name, :storage_kind, :options,
                        :minmax, :decimals, :multiple, true
                    )
                    returning id
                    """
                ),
                {
                    "type_key": type_key,
                    "display_name": display_name,
                    "storage_kind": storage_kind,
                    "options": options,
                    "minmax": minmax,
                    "decimals": decimals,
                    "multiple": multiple,
                },
            ).scalar()
        else:
            conn.execute(
                sa.text(
                    """
                    update field_types
                    set display_name = :display_name,
                        storage_kind = :storage_kind,
                        supports_options = :options,
                        supports_min_max = :minmax,
                        supports_decimal_places = :decimals,
                        supports_multiple_values = :multiple,
                        is_active = true
                    where id = :id
                    """
                ),
                {
                    "id": existing,
                    "display_name": display_name,
                    "storage_kind": storage_kind,
                    "options": options,
                    "minmax": minmax,
                    "decimals": decimals,
                    "multiple": multiple,
                },
            )
        type_ids[type_key] = str(existing)

    report_rows = conn.execute(
        sa.text(
            """
            select fd.id, fd.field_key, fd.display_name, ft.type_key as old_type,
                   count(rv.id) as value_count,
                   count(rv.integer_value) as integer_count,
                   count(rv.decimal_value) as decimal_count,
                   count(rvo.record_value_id) as multi_count
            from field_definitions fd
            join field_types ft on ft.id = fd.field_type_id
            left join record_values rv on rv.field_definition_id = fd.id
            left join record_value_options rvo on rvo.record_value_id = rv.id
            group by fd.id, fd.field_key, fd.display_name, ft.type_key
            order by fd.display_order
            """
        )
    ).mappings().all()

    for row in report_rows:
        old_type = row["old_type"]
        new_type = "text" if row["field_key"] in TEXT_CATEGORY_FIELD_KEYS else TYPE_MAPPING.get(old_type)
        if new_type is None:
            raise RuntimeError(f"Unsupported old field type during migration: {old_type}")
        if old_type == "multiple_category" and row["multi_count"]:
            raise RuntimeError("Cannot migrate multiple-category data automatically because multi-select values exist.")
        conn.execute(
            sa.text("update field_definitions set field_type_id = :type_id where id = :field_id"),
            {"type_id": type_ids[new_type], "field_id": row["id"]},
        )
        if row["field_key"] in TEXT_CATEGORY_FIELD_KEYS:
            conn.execute(
                sa.text(
                    """
                    update record_values rv
                    set text_value = fo.display_label,
                        single_option_id = null
                    from field_options fo
                    where rv.single_option_id = fo.id
                      and rv.field_definition_id = :field_id
                    """
                ),
                {"field_id": row["id"]},
            )
            conn.execute(
                sa.text("delete from field_options where field_definition_id = :field_id"),
                {"field_id": row["id"]},
            )
        conn.execute(
            sa.text(
                """
                insert into metadata_change_log (
                    id, entity_type, entity_id, entity_key, action,
                    old_value_json, new_value_json, changed_by, change_source
                )
                values (
                    gen_random_uuid(), 'field_definition', :field_id, cast(:entity_key as varchar), 'field_type_migrated',
                    jsonb_build_object(
                        'field_key', cast(:field_key as text),
                        'display_name', cast(:display_name as text),
                        'field_type', cast(:old_type as text)
                    ),
                    jsonb_build_object(
                        'field_key', cast(:field_key as text),
                        'display_name', cast(:display_name as text),
                        'field_type', cast(:new_type as text),
                        'value_count', cast(:value_count as integer),
                        'conversion_success_count', cast(:success_count as integer),
                        'conversion_failure_count', 0,
                        'warning', cast(:warning as text)
                    ),
                    'local_user', 'migration'
                )
                """
            ),
            {
                "field_id": row["id"],
                "entity_key": row["field_key"],
                "field_key": row["field_key"],
                "display_name": row["display_name"],
                "old_type": old_type,
                "new_type": new_type,
                "value_count": row["value_count"],
                "success_count": row["integer_count"] + row["decimal_count"]
                if new_type == "number"
                else row["value_count"],
                "warning": _warning(row["field_key"], old_type),
            },
        )

    op.drop_table("record_value_options")
    op.drop_column("record_values", "integer_value")
    op.drop_column("record_values", "decimal_value")
    op.execute("delete from field_types where type_key not in ('text', 'number', 'date', 'category', 'boolean')")


def _warning(field_key: str, old_type: str) -> str | None:
    if field_key in TEXT_CATEGORY_FIELD_KEYS:
        return "category option labels copied to text_value because this dataset field is now Text"
    if old_type == "multiple_category":
        return "multiple_category infrastructure retired; no multi-select values existed"
    return None


def downgrade() -> None:
    op.add_column("record_values", sa.Column("decimal_value", sa.Numeric(), nullable=True))
    op.add_column("record_values", sa.Column("integer_value", sa.Integer(), nullable=True))
    op.execute("update record_values set decimal_value = number_value where number_value is not null")
    op.drop_column("record_values", "number_value")
    op.create_table(
        "record_value_options",
        sa.Column("record_value_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("field_option_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.ForeignKeyConstraint(["field_option_id"], ["field_options.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["record_value_id"], ["record_values.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("record_value_id", "field_option_id"),
        sa.UniqueConstraint("record_value_id", "field_option_id", name="uq_record_value_option"),
    )
