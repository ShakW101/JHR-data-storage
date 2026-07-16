from uuid import uuid4

import pytest
from pydantic import ValidationError
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.database.session import engine
from app.models.audit import MetadataChangeLog
from app.models.metadata import FieldDefinition, FieldGroup, FieldOption, FieldType
from app.schemas.metadata import (
    DeleteConfirmation,
    FieldDefinitionCreate,
    FieldDefinitionCreateWithOptions,
    FieldDefinitionUpdate,
    FieldGroupCreate,
    FieldGroupReorder,
    FieldGroupUpdate,
    FieldGroupOrderItem,
    FieldOptionCreate,
    FieldOptionUpdate,
)
from app.schemas.records import FieldValueInput, RecordCreate
from app.services import metadata_service, record_service


@pytest.fixture()
def db() -> Session:
    connection = engine.connect()
    transaction = connection.begin()
    session = Session(bind=connection, expire_on_commit=False)
    try:
        yield session
    finally:
        session.close()
        transaction.rollback()
        connection.close()


def type_id(db: Session, key: str):
    value = db.scalar(select(FieldType.id).where(FieldType.type_key == key))
    assert value is not None
    return value


def group_id(db: Session):
    value = db.scalar(select(FieldGroup.id).where(FieldGroup.group_key == "general"))
    assert value is not None
    return value


def group_id_by_key(db: Session, key: str):
    value = db.scalar(select(FieldGroup.id).where(FieldGroup.group_key == key))
    assert value is not None
    return value


def field_payload(db: Session, type_key: str, *, key: str | None = None) -> FieldDefinitionCreate:
    suffix = uuid4().hex[:8]
    return FieldDefinitionCreate(
        field_key=key or f"test_field_{suffix}",
        display_name=f"Test Field {suffix}",
        description=f"Research description for test field {suffix}.",
        field_type_id=type_id(db, type_key),
        field_group_id=group_id(db),
        is_active=True,
    )


def option(value: str, label: str | None = None) -> FieldOptionCreate:
    return FieldOptionCreate(
        option_value=value,
        display_label=label or value.title(),
        description=f"Research description for option {label or value}.",
        is_active=True,
    )


def test_only_five_field_types_exist(db: Session):
    type_keys = set(db.scalars(select(FieldType.type_key)).all())
    assert type_keys == {"text", "number", "date", "category", "boolean"}


def test_existing_seed_fields_use_simplified_types(db: Session):
    rows = {
        row.field_key: row.type_key
        for row in db.execute(
            select(FieldDefinition.field_key, FieldType.type_key).join(FieldType, FieldType.id == FieldDefinition.field_type_id)
        )
    }
    assert rows["year"] == "text"
    assert rows["country"] == "text"
    assert rows["age"] == "number"
    assert rows["hospital_stay_days_cleaned"] == "number"
    assert rows["sex"] == "category"
    assert rows["antibiotic_ceftriaxone"] == "category"


def test_expected_field_groups_and_migration_mappings(db: Session):
    groups = {group.group_key: group for group in metadata_service.list_field_groups(db)}
    assert list(groups)[:5] == [
        "patient_demographics",
        "general",
        "antibiotics_given",
        "steroids_given",
        "type_of_deterioration",
    ]
    rows = {
        row.field_key: (row.display_name, row.group_key)
        for row in db.execute(
            select(FieldDefinition.field_key, FieldDefinition.display_name, FieldGroup.group_key).join(
                FieldGroup, FieldGroup.id == FieldDefinition.field_group_id
            )
        )
    }
    assert rows["age"] == ("Age", "patient_demographics")
    assert rows["sex"] == ("Sex", "patient_demographics")
    assert rows["country"] == ("Country", "patient_demographics")
    assert rows["antibiotic_ceftriaxone"] == ("Ceftriaxone", "antibiotics_given")
    assert rows["antibiotic_penicillin"] == ("Penicillin", "antibiotics_given")
    assert rows["antibiotic_other"] == ("Other", "antibiotics_given")
    meropenem_key = "antibiotic_meropenem" if "antibiotic_meropenem" in rows else "antibiotic_meropenum"
    assert rows[meropenem_key][1] == "antibiotics_given"
    assert rows["steroid_hydrocortisone"] == ("Hydrocortisone", "steroids_given")
    assert rows["steroid_dexamethasone"] == ("Dexamethasone", "steroids_given")
    assert rows["steroid_methylprednisolone"] == ("Methylprednisolone", "steroids_given")
    assert all(group_key == "type_of_deterioration" for key, (_name, group_key) in rows.items() if key.startswith("tod_"))
    assert not any("steriod" in key for key in rows)


def test_group_crud_reorder_delete_and_audit(db: Session):
    suffix = uuid4().hex[:8]
    group = metadata_service.create_field_group(
        db,
        FieldGroupCreate(
            group_key=f"test_group_{suffix}",
            display_name=f"Test Group {suffix}",
            description="Initial",
            display_order=999,
            is_active=True,
        ),
    )
    assert group.field_count == 0
    with pytest.raises(ValueError, match="key already exists"):
        metadata_service.create_field_group(
            db,
            FieldGroupCreate(
                group_key=group.group_key,
                display_name=f"Other {suffix}",
                description="Duplicate group description.",
                display_order=1000,
                is_active=True,
            ),
        )

    updated = metadata_service.update_field_group(
        db, group.id, FieldGroupUpdate(display_name=f"Renamed Group {suffix}", description="Changed", is_active=False)
    )
    assert updated.display_name == f"Renamed Group {suffix}"
    assert updated.description == "Changed"
    assert updated.is_active is False

    reordered = metadata_service.reorder_field_groups(
        db, FieldGroupReorder(groups=[FieldGroupOrderItem(id=group.id, display_order=5)])
    )
    assert any(item.id == group.id and item.display_order == 5 for item in reordered)

    metadata_service.delete_field_group(db, group.id, DeleteConfirmation(confirmation_text=updated.display_name))
    assert db.get(FieldGroup, group.id) is None
    actions = db.scalars(select(MetadataChangeLog.action)).all()
    assert "field_group_created" in actions
    assert "field_group_deactivated" in actions
    assert "field_group_reordered" in actions
    assert "field_group_deleted" in actions


def test_group_description_is_required_and_trimmed(db: Session):
    suffix = uuid4().hex[:8]
    with pytest.raises(ValidationError):
        FieldGroupCreate(
            group_key=f"blank_group_{suffix}",
            display_name="Blank Group",
            description="   ",
        )
    group = metadata_service.create_field_group(
        db,
        FieldGroupCreate(
            group_key=f"described_group_{suffix}",
            display_name="Described Group",
            description="  Group research context.  ",
        ),
    )
    assert group.description == "Group research context."


def test_block_group_deletion_when_fields_reference_it(db: Session):
    group = db.get(FieldGroup, group_id(db))
    assert group is not None
    usage = metadata_service.field_group_usage_count(db, group.id)
    assert usage > 0
    with pytest.raises(metadata_service.MetadataConflictError):
        metadata_service.delete_field_group(db, group.id, DeleteConfirmation(confirmation_text=group.display_name))


def test_field_reassignment_preserves_record_values_and_rejects_inactive_group(db: Session):
    field = metadata_service.create_field_definition(db, field_payload(db, "number"))
    record_service.create_record(db, RecordCreate(values=[FieldValueInput(field_key=field.field_key, value="7")]))
    target = metadata_service.create_field_group(
        db,
            FieldGroupCreate(
                group_key=f"target_group_{uuid4().hex[:8]}",
                display_name=f"Target Group {uuid4().hex[:8]}",
                description="Target group description for reassignment testing.",
                display_order=500,
                is_active=True,
            ),
    )
    metadata_service.update_field_definition(db, field.id, FieldDefinitionUpdate(field_group_id=target.id))
    assert metadata_service.field_usage_count(db, field.id) == 1

    inactive = metadata_service.create_field_group(
        db,
            FieldGroupCreate(
                group_key=f"inactive_group_{uuid4().hex[:8]}",
                display_name=f"Inactive Group {uuid4().hex[:8]}",
                description="Inactive group description for reassignment testing.",
                display_order=501,
                is_active=False,
            ),
    )
    with pytest.raises(ValueError, match="active group"):
        metadata_service.update_field_definition(db, field.id, FieldDefinitionUpdate(field_group_id=inactive.id))


def test_no_active_field_uses_obsolete_type(db: Session):
    count = db.scalar(
        select(func.count())
        .select_from(FieldDefinition)
        .join(FieldType, FieldType.id == FieldDefinition.field_type_id)
        .where(FieldDefinition.is_active.is_(True), FieldType.type_key.not_in({"text", "number", "date", "category", "boolean"}))
    )
    assert count == 0


def test_create_categorical_field_with_initial_options_and_audit(db: Session):
    payload = FieldDefinitionCreateWithOptions(
        field=field_payload(db, "category"),
        options=[option("mild", "Mild"), option("moderate", "Moderate")],
    )
    field = metadata_service.create_field_definition_with_options(db, payload)
    options = metadata_service.list_field_options(db, field.id)

    assert [item.option_value for item in options] == ["mild", "moderate"]
    audit_actions = db.scalars(select(MetadataChangeLog.action)).all()
    assert "field_created" in audit_actions
    assert audit_actions.count("category_created") >= 2


def test_field_and_option_descriptions_are_required(db: Session):
    with pytest.raises(ValidationError):
        FieldDefinitionCreate(
            field_key=f"missing_description_{uuid4().hex[:8]}",
            display_name="Missing Description",
            field_type_id=type_id(db, "number"),
            field_group_id=group_id(db),
        )
    with pytest.raises(ValidationError):
        FieldOptionCreate(option_value="yes", display_label="Yes", description=" ")


def test_create_field_with_invalid_duplicate_option_rolls_back(db: Session):
    payload = FieldDefinitionCreateWithOptions.model_construct(
        field=field_payload(db, "category"),
        options=[option("same", "Same"), option("same", "Other")],
    )
    with pytest.raises(ValueError):
        metadata_service.create_field_definition_with_options(db, payload)
    assert db.scalar(select(FieldDefinition).where(FieldDefinition.field_key == payload.field.field_key)) is None


def test_duplicate_display_labels_are_rejected(db: Session):
    payload = FieldDefinitionCreateWithOptions.model_construct(
        field=field_payload(db, "category"),
        options=[option("a", "Duplicate"), option("b", "duplicate")],
    )
    with pytest.raises(ValueError):
        metadata_service.create_field_definition_with_options(db, payload)


def test_add_option_to_existing_category_and_reject_numeric_field(db: Session):
    category = metadata_service.create_field_definition_with_options(
        db,
        FieldDefinitionCreateWithOptions(
            field=field_payload(db, "category"),
            options=[option("base", "Base")],
        ),
    )
    created = metadata_service.create_field_option(db, category.id, option("new", "New"))
    assert created.option_value == "new"

    numeric = metadata_service.create_field_definition(db, field_payload(db, "number"))
    with pytest.raises(ValueError, match="does not support"):
        metadata_service.create_field_option(db, numeric.id, option("bad", "Bad"))


def test_edit_activate_deactivate_option_and_audit(db: Session):
    field = metadata_service.create_field_definition_with_options(
        db,
        FieldDefinitionCreateWithOptions(field=field_payload(db, "category"), options=[option("a", "A")]),
    )
    opt = metadata_service.list_field_options(db, field.id)[0]
    updated = metadata_service.update_field_option(
        db,
        opt.id,
        FieldOptionUpdate(display_label="Alpha", description="Alpha option research meaning.", is_active=False),
    )
    assert updated.display_label == "Alpha"
    assert updated.description == "Alpha option research meaning."
    assert updated.is_active is False
    actions = db.scalars(select(MetadataChangeLog.action)).all()
    assert "category_deactivated" in actions


def test_description_status_reports_placeholders_and_constraints(db: Session):
    placeholder_field = metadata_service.create_field_definition_with_options(
        db,
        FieldDefinitionCreateWithOptions(
            field=field_payload(db, "category"),
            options=[
                FieldOptionCreate(
                    option_value="needs_review",
                    display_label="Needs review",
                    description="TODO: Clarify the research meaning of this category option.",
                    is_active=True,
                )
            ],
        ),
    )
    status = metadata_service.description_status(db)
    assert status["missing_group_descriptions"] == []
    assert status["missing_field_descriptions"] == []
    assert status["missing_option_descriptions"] == []
    assert any(
        item["entity_key"] == f"{placeholder_field.field_key}:needs_review"
        for item in status["placeholder_descriptions"]
    )
    assert status["is_complete"] is False

    constraints = {row[0] for row in db.execute(text("select conname from pg_constraint")).all()}
    assert "ck_field_groups_description_nonempty" in constraints
    assert "ck_field_definitions_description_nonempty" in constraints
    assert "ck_field_options_description_nonempty" in constraints


def test_description_update_audit_actions(db: Session):
    field = metadata_service.create_field_definition(db, field_payload(db, "number"))
    metadata_service.update_field_definition(
        db,
        field.id,
        FieldDefinitionUpdate(description="Updated field research description."),
    )
    actions = db.scalars(select(MetadataChangeLog.action)).all()
    assert "field_description_changed" in actions


def test_delete_unused_option_and_block_used_category_option(db: Session):
    field = metadata_service.create_field_definition_with_options(
        db,
        FieldDefinitionCreateWithOptions(
            field=field_payload(db, "category"),
            options=[option("unused", "Unused"), option("used", "Used")],
        ),
    )
    unused, used = metadata_service.list_field_options(db, field.id)
    metadata_service.delete_field_option(db, unused.id, DeleteConfirmation(confirmation_text="Unused"))
    assert db.get(FieldOption, unused.id) is None

    record_service.create_record(
        db,
        RecordCreate(values=[FieldValueInput(field_key=field.field_key, value=used.option_value)]),
    )
    with pytest.raises(metadata_service.MetadataConflictError):
        metadata_service.delete_field_option(db, used.id, DeleteConfirmation(confirmation_text="Used"))


def test_old_multiple_category_type_is_not_available(db: Session):
    assert db.scalar(select(FieldType).where(FieldType.type_key == "multiple_category")) is None


def test_old_type_keys_are_rejected(db: Session):
    old_type = FieldType(
        type_key="legacy_integer",
        display_name="Legacy Integer",
        storage_kind="integer",
        supports_options=False,
        supports_min_max=True,
        supports_decimal_places=False,
        supports_multiple_values=False,
        is_active=True,
    )
    db.add(old_type)
    db.flush()
    payload = FieldDefinitionCreate(
        field_key=f"legacy_{uuid4().hex[:8]}",
        display_name="Legacy",
        description="Legacy test field description.",
        field_type_id=old_type.id,
        field_group_id=group_id(db),
    )
    with pytest.raises(ValueError, match="Unsupported field type"):
        metadata_service.create_field_definition(db, payload)


def test_category_remains_single_select(db: Session):
    field = metadata_service.create_field_definition_with_options(
        db,
        FieldDefinitionCreateWithOptions(
            field=field_payload(db, "category"),
            options=[option("unused", "Unused"), option("used", "Used")],
        ),
    )
    unused, used = metadata_service.list_field_options(db, field.id)
    metadata_service.delete_field_option(db, unused.id, DeleteConfirmation(confirmation_text="Unused"))
    record_service.create_record(
        db,
        RecordCreate(values=[FieldValueInput(field_key=field.field_key, value=used.option_value)]),
    )
    assert metadata_service.option_usage_count(db, used.id) == 1
    with pytest.raises(metadata_service.MetadataConflictError):
        metadata_service.delete_field_option(db, used.id, DeleteConfirmation(confirmation_text="Used"))


def test_delete_unused_field_with_options_and_confirmation(db: Session):
    field = metadata_service.create_field_definition_with_options(
        db,
        FieldDefinitionCreateWithOptions(field=field_payload(db, "category"), options=[option("a", "A")]),
    )
    with pytest.raises(ValueError):
        metadata_service.delete_field_definition(db, field.id, DeleteConfirmation(confirmation_text="wrong"))
    metadata_service.delete_field_definition(db, field.id, DeleteConfirmation(confirmation_text=field.display_name))
    assert db.get(FieldDefinition, field.id) is None
    assert "field_deleted" in db.scalars(select(MetadataChangeLog.action)).all()


def test_block_field_deletion_when_records_use_it(db: Session):
    field = metadata_service.create_field_definition(db, field_payload(db, "number"))
    record_service.create_record(db, RecordCreate(values=[FieldValueInput(field_key=field.field_key, value="7")]))
    assert metadata_service.field_usage_count(db, field.id) == 1
    with pytest.raises(metadata_service.MetadataConflictError):
        metadata_service.delete_field_definition(db, field.id, DeleteConfirmation(confirmation_text=field.display_name))
