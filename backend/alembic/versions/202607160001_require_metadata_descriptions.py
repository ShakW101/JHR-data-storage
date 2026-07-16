"""require metadata descriptions

Revision ID: 202607160001
Revises: 202607150002
Create Date: 2026-07-16
"""

from collections.abc import Sequence
import json

import sqlalchemy as sa
from alembic import op

revision: str = "202607160001"
down_revision: str | None = "202607150002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

GROUP_DESCRIPTIONS = {
    "patient_demographics": "Demographic characteristics of the patient described in the case report.",
    "general": "General case-report information, clinical course details, outcomes, and derived bins not covered by a more specific group.",
    "antibiotics_given": "Antibiotic treatments administered to the patient before or during the reported clinical course.",
    "steroids_given": "Steroid treatments administered to the patient during the reported clinical course.",
    "type_of_deterioration": "Clinical deterioration reported after the administration of antibiotics.",
}

FIELD_DESCRIPTIONS = {
    "year": "The publication year or combined publication-year text associated with the reported case.",
    "age": "The age of the patient, expressed in years.",
    "sex": "The reported sex of the patient or patient group.",
    "country": "The country or countries associated with the reported patient case or publication.",
    "fever_duration": "The duration of fever reported for the patient, expressed in days when available.",
    "antibiotic_other": "Other antibiotic treatment information that was not normalized into one of the named antibiotic fields.",
    "first_dose_antibiotic_deterioration_time": "Time interval between the first antibiotic dose and subsequent clinical deterioration.",
    "platelet_count": "Categorized platelet count status reported for the patient during the clinical course.",
    "death": "Whether the reported patient died during the clinical course.",
    "lepto_confirmed": "Whether leptospirosis was reported as confirmed in the source case.",
    "icu_care": "Intensive care or ventilation status reported for the patient.",
    "duration_of_illness_days_binned": "Binned duration of the patient's illness in days.",
    "fever_duration_binned": "Binned duration of fever in days.",
    "hospital_stay_days_cleaned": "Cleaned hospital-stay duration expressed in days, including decimal day conversions where applicable.",
    "hospital_stay_binned": "Binned duration of hospital stay in days.",
}


def upgrade() -> None:
    conn = op.get_bind()
    op.add_column("field_options", sa.Column("description", sa.Text(), nullable=True))

    _populate_group_descriptions(conn)
    _populate_field_descriptions(conn)
    _populate_option_descriptions(conn)

    op.alter_column("field_groups", "description", existing_type=sa.Text(), nullable=False)
    op.alter_column("field_definitions", "description", existing_type=sa.Text(), nullable=False)
    op.alter_column("field_options", "description", existing_type=sa.Text(), nullable=False)
    op.create_check_constraint(
        "ck_field_groups_description_nonempty",
        "field_groups",
        "length(btrim(description)) > 0",
    )
    op.create_check_constraint(
        "ck_field_definitions_description_nonempty",
        "field_definitions",
        "length(btrim(description)) > 0",
    )
    op.create_check_constraint(
        "ck_field_options_description_nonempty",
        "field_options",
        "length(btrim(description)) > 0",
    )


def downgrade() -> None:
    op.drop_constraint("ck_field_options_description_nonempty", "field_options", type_="check")
    op.drop_constraint("ck_field_definitions_description_nonempty", "field_definitions", type_="check")
    op.drop_constraint("ck_field_groups_description_nonempty", "field_groups", type_="check")
    op.alter_column("field_groups", "description", existing_type=sa.Text(), nullable=True)
    op.alter_column("field_definitions", "description", existing_type=sa.Text(), nullable=True)
    op.drop_column("field_options", "description")


def _populate_group_descriptions(conn) -> None:
    rows = conn.execute(sa.text("select id, group_key, display_name, description from field_groups")).mappings().all()
    for row in rows:
        current = _clean(row["description"])
        description = current or GROUP_DESCRIPTIONS.get(
            row["group_key"],
            f"TODO: Add a clear research description for the {row['display_name']} field group.",
        )
        if description != current:
            conn.execute(
                sa.text("update field_groups set description = :description where id = :id"),
                {"id": row["id"], "description": description},
            )
            _log(
                conn,
                "field_group",
                row["id"],
                row["group_key"],
                "group_description_created",
                {"description": current} if current else None,
                {"description": description},
            )


def _populate_field_descriptions(conn) -> None:
    rows = conn.execute(
        sa.text(
            """
            select fd.id, fd.field_key, fd.display_name, fd.description, fd.help_text,
                   ft.storage_kind, coalesce(fg.group_key, 'general') as group_key
            from field_definitions fd
            join field_types ft on ft.id = fd.field_type_id
            left join field_groups fg on fg.id = fd.field_group_id
            """
        )
    ).mappings().all()
    for row in rows:
        current = _clean(row["description"])
        help_text = _clean(row["help_text"])
        description = current or help_text or _field_description(row)
        if description != current:
            conn.execute(
                sa.text("update field_definitions set description = :description where id = :id"),
                {"id": row["id"], "description": description},
            )
            _log(
                conn,
                "field_definition",
                row["id"],
                row["field_key"],
                "field_description_created",
                {"description": current} if current else None,
                {"description": description, "from_help_text": bool(help_text and not current)},
            )


def _populate_option_descriptions(conn) -> None:
    rows = conn.execute(
        sa.text(
            """
            select fo.id, fo.option_value, fo.display_label,
                   fd.field_key, fd.display_name, coalesce(fg.group_key, 'general') as group_key
            from field_options fo
            join field_definitions fd on fd.id = fo.field_definition_id
            left join field_groups fg on fg.id = fd.field_group_id
            """
        )
    ).mappings().all()
    for row in rows:
        description = _option_description(row)
        conn.execute(
            sa.text("update field_options set description = :description where id = :id"),
            {"id": row["id"], "description": description},
        )
        _log(
            conn,
            "field_option",
            row["id"],
            f"{row['field_key']}:{row['option_value']}",
            "category_description_created",
            None,
            {"description": description, "option_value": row["option_value"], "field_key": row["field_key"]},
        )


def _field_description(row) -> str:
    key = row["field_key"]
    display = _sentence_label(row["display_name"])
    if key in FIELD_DESCRIPTIONS:
        return FIELD_DESCRIPTIONS[key]
    if key.startswith("antibiotic_"):
        return f"Indicates whether {display} was reported as having been administered to the patient."
    if key.startswith("steroid_"):
        return f"Indicates whether {display} was reported as having been administered to the patient."
    if key.startswith("tod_"):
        return f"Indicates whether {display} was reported as a clinical deterioration after antibiotic administration."
    return f"TODO: Add a clear research description for the {row['display_name']} field."


def _option_description(row) -> str:
    key = row["field_key"]
    value = row["option_value"]
    display = _sentence_label(row["display_name"])
    if value == "yo":
        return "TODO: Clarify the research meaning of this category option before using it for AI extraction."
    if key.startswith("antibiotic_"):
        treatment = display
        return _yes_no_nm(value, f"{treatment} was explicitly reported as having been administered.", f"the source explicitly reported that {treatment} was not administered.", f"the source did not mention whether {treatment} was administered.")
    if key.startswith("steroid_"):
        treatment = display
        return _yes_no_nm(value, f"{treatment} was explicitly reported as having been administered.", f"the source explicitly reported that {treatment} was not administered.", f"the source did not mention whether {treatment} was administered.")
    if key.startswith("tod_"):
        return _yes_no_nm(value, f"{display} was explicitly reported as a deterioration after antibiotic administration.", f"the source explicitly reported that {display} was not present as a deterioration after antibiotic administration.", f"the source did not mention {display} as a deterioration after antibiotic administration.")
    if key == "sex":
        return {"M": "The patient was reported as male.", "F": "The patient was reported as female.", "FM": "The case report included both female and male patients."}.get(value, f"Sex category {value} as reported in the source.")
    if key in {"duration_of_illness_days_binned", "fever_duration_binned", "hospital_stay_binned"}:
        if value == "NM":
            return f"The source did not mention enough information to assign the {display} category."
        return f"The reported value falls within the {value} category for {display}."
    if key == "first_dose_antibiotic_deterioration_time":
        if value == "NM":
            return "The source did not mention the time between first antibiotic dose and deterioration."
        return f"Deterioration was reported {value} after the first antibiotic dose."
    if key == "icu_care":
        if value == "NM":
            return "The source did not mention ICU care or ventilation status."
        return f"ICU care status was categorized as {value} in the source data."
    if key == "platelet_count":
        if value == "NM":
            return "The source did not mention platelet count status."
        return f"Platelet count status was categorized as {value}."
    if key == "death":
        return "The patient was explicitly reported to have died during the clinical course."
    if key == "lepto_confirmed":
        return "Leptospirosis was explicitly reported as confirmed in the source."
    return f"Category value {value} as interpreted specifically for the {row['display_name']} field."


def _yes_no_nm(value: str, yes: str, no: str, nm: str) -> str:
    if value == "Yes":
        return yes
    if value == "No":
        return no
    if value == "NM":
        return nm
    return f"Category value {value} as interpreted specifically for this field."


def _sentence_label(value: str) -> str:
    return value[:1].lower() + value[1:] if value else value


def _clean(value: str | None) -> str | None:
    if value is None:
        return None
    trimmed = value.strip()
    return trimmed or None


def _log(conn, entity_type: str, entity_id, entity_key: str, action: str, old_value: dict | None, new_value: dict | None) -> None:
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
