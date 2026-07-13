"""add field group management metadata

Revision ID: 202607130003
Revises: 202607130002
Create Date: 2026-07-13
"""

from collections.abc import Sequence
import json

import sqlalchemy as sa
from alembic import op

revision: str = "202607130003"
down_revision: str | None = "202607130002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

GROUPS = [
    ("patient_demographics", "Patient Demographics", "Patient age, sex, and country fields.", 10),
    ("general", "General", None, 20),
    ("antibiotics_given", "Antibiotics Given", "Antibiotics recorded as given in the source data.", 30),
    ("steroids_given", "Steroids Given", "Steroids recorded as given in the source data.", 40),
    (
        "type_of_deterioration",
        "Type of Deterioration",
        "Fields whose keys start with tod_. The prefix means Type of Deterioration.",
        50,
    ),
]

FIELD_MOVES = {
    "patient_demographics": {
        "age": "Age",
        "sex": "Sex",
        "country": "Country",
    },
    "antibiotics_given": {
        "antibiotic_penicillin": "Penicillin",
        "antibiotic_doxycycline": "Doxycycline",
        "antibiotic_ceftriaxone": "Ceftriaxone",
        "antibiotic_ampicillin": "Ampicillin",
        "antibiotic_meropenum": "Meropenum",
        "antibiotic_meropenem": "Meropenem",
        "antibiotic_other": "Other",
    },
    "steroids_given": {
        "steroid_hydrocortisone": "Hydrocortisone",
        "steroid_dexamethasone": "Dexamethasone",
        "steroid_methylprednisolone": "Methylprednisolone",
    },
}

STEROID_KEY_FIXES = {
    "steriod_hydrocortisone": "steroid_hydrocortisone",
    "steriod_dexamethasone": "steroid_dexamethasone",
    "steriod_methylprednisolone": "steroid_methylprednisolone",
}


def upgrade() -> None:
    conn = op.get_bind()
    op.create_index("ix_field_groups_display_order", "field_groups", ["display_order"], unique=False)

    group_ids = _ensure_groups(conn)
    _fix_steroid_keys(conn)
    _move_fields(conn, group_ids)


def downgrade() -> None:
    op.drop_index("ix_field_groups_display_order", table_name="field_groups")


def _ensure_groups(conn) -> dict[str, str]:
    group_ids: dict[str, str] = {}
    for group_key, display_name, description, display_order in GROUPS:
        existing = conn.execute(
            sa.text("select id, display_name, description, display_order, is_active from field_groups where group_key = :group_key"),
            {"group_key": group_key},
        ).mappings().first()
        if existing is None:
            group_id = conn.execute(
                sa.text(
                    """
                    insert into field_groups (id, group_key, display_name, description, display_order, is_active)
                    values (gen_random_uuid(), :group_key, :display_name, :description, :display_order, true)
                    returning id
                    """
                ),
                {
                    "group_key": group_key,
                    "display_name": display_name,
                    "description": description,
                    "display_order": display_order,
                },
            ).scalar_one()
            _log_group(conn, group_id, group_key, "field_group_created", None, {
                "group_key": group_key,
                "display_name": display_name,
                "description": description,
                "display_order": display_order,
                "is_active": True,
            })
        else:
            group_id = existing["id"]
            old = {
                "group_key": group_key,
                "display_name": existing["display_name"],
                "description": existing["description"],
                "display_order": existing["display_order"],
                "is_active": existing["is_active"],
            }
            conn.execute(
                sa.text(
                    """
                    update field_groups
                    set display_name = :display_name,
                        description = coalesce(description, :description),
                        display_order = :display_order,
                        is_active = true
                    where id = :id
                    """
                ),
                {
                    "id": group_id,
                    "display_name": display_name,
                    "description": description,
                    "display_order": display_order,
                },
            )
            if old["display_name"] != display_name or old["display_order"] != display_order or not old["is_active"]:
                _log_group(conn, group_id, group_key, "field_group_updated", old, {
                    "group_key": group_key,
                    "display_name": display_name,
                    "description": old["description"] or description,
                    "display_order": display_order,
                    "is_active": True,
                })
        group_ids[group_key] = str(group_id)
    return group_ids


def _fix_steroid_keys(conn) -> None:
    for old_key, new_key in STEROID_KEY_FIXES.items():
        old_field = conn.execute(
            sa.text("select id, display_name from field_definitions where field_key = :field_key"),
            {"field_key": old_key},
        ).mappings().first()
        if old_field is None:
            continue
        duplicate = conn.execute(
            sa.text("select id from field_definitions where field_key = :field_key"),
            {"field_key": new_key},
        ).first()
        if duplicate is not None:
            raise RuntimeError(f"Both {old_key} and {new_key} exist; refusing to merge field data automatically.")
        conn.execute(
            sa.text("update field_definitions set field_key = :new_key where id = :id"),
            {"id": old_field["id"], "new_key": new_key},
        )
        _log_field(conn, old_field["id"], new_key, "field_key_corrected", {
            "field_key": old_key,
            "display_name": old_field["display_name"],
        }, {
            "field_key": new_key,
            "display_name": old_field["display_name"],
            "correction": "steriod prefix corrected to steroid",
        })


def _move_fields(conn, group_ids: dict[str, str]) -> None:
    for group_key, fields in FIELD_MOVES.items():
        for field_key, display_name in fields.items():
            row = conn.execute(
                sa.text(
                    """
                    select fd.id, fd.field_key, fd.display_name, fd.field_group_id, fg.group_key as old_group_key
                    from field_definitions fd
                    left join field_groups fg on fg.id = fd.field_group_id
                    where fd.field_key = :field_key
                    """
                ),
                {"field_key": field_key},
            ).mappings().first()
            if row is None:
                continue
            old = {
                "field_key": row["field_key"],
                "display_name": row["display_name"],
                "field_group_id": str(row["field_group_id"]) if row["field_group_id"] else None,
                "field_group_key": row["old_group_key"],
            }
            conn.execute(
                sa.text(
                    """
                    update field_definitions
                    set field_group_id = :group_id,
                        display_name = :display_name
                    where id = :field_id
                    """
                ),
                {
                    "field_id": row["id"],
                    "group_id": group_ids[group_key],
                    "display_name": display_name,
                },
            )
            if row["display_name"] != display_name or str(row["field_group_id"]) != group_ids[group_key]:
                _log_field(conn, row["id"], row["field_key"], "field_group_changed", old, {
                    "field_key": row["field_key"],
                    "display_name": display_name,
                    "field_group_id": group_ids[group_key],
                    "field_group_key": group_key,
                    "change_source": "requested field group migration",
                })

    tod_group_id = group_ids["type_of_deterioration"]
    tod_rows = conn.execute(
        sa.text(
            """
            select fd.id, fd.field_key, fd.display_name, fd.field_group_id, fg.group_key as old_group_key
            from field_definitions fd
            left join field_groups fg on fg.id = fd.field_group_id
            where fd.field_key like 'tod_%'
            """
        )
    ).mappings().all()
    for row in tod_rows:
        if str(row["field_group_id"]) == tod_group_id:
            continue
        conn.execute(
            sa.text("update field_definitions set field_group_id = :group_id where id = :field_id"),
            {"field_id": row["id"], "group_id": tod_group_id},
        )
        _log_field(conn, row["id"], row["field_key"], "field_group_changed", {
            "field_key": row["field_key"],
            "display_name": row["display_name"],
            "field_group_id": str(row["field_group_id"]) if row["field_group_id"] else None,
            "field_group_key": row["old_group_key"],
        }, {
            "field_key": row["field_key"],
            "display_name": row["display_name"],
            "field_group_id": tod_group_id,
            "field_group_key": "type_of_deterioration",
        })


def _log_group(conn, entity_id, entity_key: str, action: str, old_value: dict | None, new_value: dict | None) -> None:
    _log_metadata(conn, "field_group", entity_id, entity_key, action, old_value, new_value)


def _log_field(conn, entity_id, entity_key: str, action: str, old_value: dict | None, new_value: dict | None) -> None:
    _log_metadata(conn, "field_definition", entity_id, entity_key, action, old_value, new_value)


def _log_metadata(
    conn,
    entity_type: str,
    entity_id,
    entity_key: str,
    action: str,
    old_value: dict | None,
    new_value: dict | None,
) -> None:
    conn.execute(
        sa.text(
            """
            insert into metadata_change_log (
                id, entity_type, entity_id, entity_key, action,
                old_value_json, new_value_json, changed_by, change_source
            )
            values (
                gen_random_uuid(), :entity_type, :entity_id, :entity_key, :action,
                cast(:old_value as jsonb), cast(:new_value as jsonb), 'local_user', 'migration'
            )
            """
        ),
        {
            "entity_type": entity_type,
            "entity_id": entity_id,
            "entity_key": entity_key,
            "action": action,
            "old_value": None if old_value is None else json.dumps(old_value),
            "new_value": None if new_value is None else json.dumps(new_value),
        },
    )
