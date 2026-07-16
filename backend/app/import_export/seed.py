from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.import_export.inference import InferredColumn, infer_columns
from app.models.metadata import FieldDefinition, FieldGroup, FieldOption, FieldType
from app.models.records import Record
from app.schemas.records import FieldValueInput, RecordCreate
from app.services.metadata_service import seed_field_types
from app.services.record_service import create_record


@dataclass
class SeedSummary:
    records_created: int = 0
    fields_created: int = 0
    options_created: int = 0
    skipped_rows: int = 0
    invalid_values: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    inferred_field_types: dict[str, str] = field(default_factory=dict)


def seed_from_csv(db: Session, csv_path: Path, *, dry_run: bool = False) -> SeedSummary:
    df = pd.read_csv(csv_path, dtype=str, keep_default_na=False)
    df = df.apply(lambda col: col.map(lambda value: value.strip() if isinstance(value, str) else value))
    inferred = infer_columns(df)
    summary = SeedSummary()

    seed_field_types(db)
    _ensure_groups(db)
    db.flush()

    types = {ft.type_key: ft for ft in db.scalars(select(FieldType)).all()}
    groups = {fg.group_key: fg for fg in db.scalars(select(FieldGroup)).all()}
    fields_by_key = {fd.field_key: fd for fd in db.scalars(select(FieldDefinition)).all()}

    for index, info in enumerate(inferred):
        summary.inferred_field_types[info.field_key] = info.field_type
        summary.warnings.extend([f"{info.field_key}: {warning}" for warning in info.warnings])
        if info.field_key not in fields_by_key:
            field_def = FieldDefinition(
                field_key=info.field_key,
                display_name=info.display_name,
                source_column_name=info.source_column,
                field_type_id=types[info.field_type].id,
                field_group_id=groups[info.group_key].id,
                description=_field_description(info.field_key, info.display_name, info.group_key),
                display_order=index,
                is_required=False,
                allow_null=True,
                is_active=True,
                minimum_value=0 if info.field_key == "age" else None,
                maximum_value=130 if info.field_key == "age" else None,
                decimal_places=None,
                unit="days" if "duration" in info.field_key or "stay" in info.field_key else None,
                help_text="Text field; combined years are allowed." if info.field_key == "year" else None,
                show_in_table=info.field_key in {"year", "age", "sex", "country", "death", "lepto_confirmed"},
                is_searchable=info.field_type == "text",
                is_filterable=info.field_type == "category",
            )
            db.add(field_def)
            db.flush()
            fields_by_key[info.field_key] = field_def
            summary.fields_created += 1
        else:
            field_def = fields_by_key[info.field_key]
            if not field_def.description or not field_def.description.strip():
                field_def.description = _field_description(info.field_key, info.display_name, info.group_key)
            if info.field_type == "number" and field_def.decimal_places is not None:
                field_def.decimal_places = None
                summary.warnings.append(f"{info.field_key}: relaxed decimal precision to preserve source values.")
        summary.options_created += _ensure_options(db, fields_by_key[info.field_key], info)

    db.flush()
    if not dry_run:
        db.commit()

    existing_records = db.scalar(select(Record).limit(1))
    if existing_records is None:
        for row_index, row in df.iterrows():
            identifier = f"JHR-{row_index + 1:04d}"
            values = []
            for info in inferred:
                raw = str(row[info.source_column]).strip()
                if raw == "":
                    continue
                values.append(FieldValueInput(field_key=info.field_key, value=raw))
            try:
                if not dry_run:
                    create_record(
                        db,
                        RecordCreate(record_identifier=identifier, values=values),
                        change_source="seed",
                    )
                summary.records_created += 1
            except Exception as exc:  # noqa: BLE001 - seed summary must keep going in dry reports
                db.rollback()
                summary.skipped_rows += 1
                summary.invalid_values.append(f"Row {row_index + 2}: {exc}")
    else:
        summary.warnings.append("Records already exist; seed skipped record creation to remain idempotent.")

    if dry_run:
        db.rollback()
    else:
        db.commit()
    return summary


def _ensure_groups(db: Session) -> None:
    existing = {fg.group_key for fg in db.scalars(select(FieldGroup)).all()}
    group_specs = [
        ("patient_demographics", "Patient Demographics", "Patient age, sex, and country fields.", 10),
        (
            "general",
            "General",
            "General case-report information, clinical course details, outcomes, and derived bins not covered by a more specific group.",
            20,
        ),
        ("antibiotics_given", "Antibiotics Given", "Antibiotics recorded as given in the source data.", 30),
        ("steroids_given", "Steroids Given", "Steroids recorded as given in the source data.", 40),
        (
            "type_of_deterioration",
            "Type of Deterioration",
            "Fields whose keys start with tod_. The prefix means Type of Deterioration.",
            50,
        ),
    ]
    for group_key, display_name, description, display_order in group_specs:
        if group_key not in existing:
            db.add(
                FieldGroup(
                    group_key=group_key,
                    display_name=display_name,
                    description=description,
                    display_order=display_order,
                    is_active=True,
                )
            )
        else:
            group = db.scalar(select(FieldGroup).where(FieldGroup.group_key == group_key))
            if group is not None and (not group.description or not group.description.strip()):
                group.description = description


def _ensure_options(db: Session, field_def: FieldDefinition, info: InferredColumn) -> int:
    if not info.options:
        return 0
    existing = {
        option.option_value
        for option in db.scalars(
            select(FieldOption).where(FieldOption.field_definition_id == field_def.id)
        ).all()
    }
    created = 0
    for order, value in enumerate(info.options):
        if value not in existing:
            db.add(
                FieldOption(
                    field_definition_id=field_def.id,
                    option_value=value,
                    display_label=value,
                    description=_option_description(field_def.field_key, field_def.display_name, value),
                    display_order=order,
                    is_active=True,
                )
            )
            created += 1
    return created


def _field_description(field_key: str, display_name: str, group_key: str) -> str:
    if field_key == "year":
        return "The publication year or combined publication-year text associated with the reported case."
    if field_key == "age":
        return "The age of the patient, expressed in years."
    if field_key == "sex":
        return "The reported sex of the patient or patient group."
    if field_key == "country":
        return "The country or countries associated with the reported patient case or publication."
    if field_key.startswith("antibiotic_"):
        return f"Indicates whether {display_name} was reported as having been administered to the patient."
    if field_key.startswith("steroid_"):
        return f"Indicates whether {display_name} was reported as having been administered to the patient."
    if field_key.startswith("tod_"):
        return f"Indicates whether {display_name} was reported as a clinical deterioration after antibiotic administration."
    if group_key == "type_of_deterioration":
        return f"Clinical deterioration item: {display_name} after antibiotic administration."
    return f"Research metadata field representing {display_name} in the reported leptospirosis case."


def _option_description(field_key: str, display_name: str, option_value: str) -> str:
    label = display_name[:1].lower() + display_name[1:]
    if option_value == "NM":
        return f"The source did not mention enough information to determine {label}."
    if option_value == "Yes":
        return f"{display_name} was explicitly reported as present for this field."
    if option_value == "No":
        return f"The source explicitly reported that {label} was not present for this field."
    if field_key == "sex":
        return f"Patient sex category reported as {option_value}."
    return f"Category value {option_value} as interpreted specifically for the {display_name} field."
