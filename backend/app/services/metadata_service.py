from uuid import UUID

from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.models.audit import MetadataChangeLog
from app.models.metadata import FieldDefinition, FieldGroup, FieldOption, FieldType
from app.models.records import RecordValue
from app.schemas.metadata import (
    DeleteConfirmation,
    FieldDefinitionCreate,
    FieldDefinitionCreateWithOptions,
    FieldDefinitionUpdate,
    FieldGroupCreate,
    FieldGroupUpdate,
    FieldOptionCreate,
    FieldOptionUpdate,
)
from app.validation.engine import field_has_values


class MetadataConflictError(ValueError):
    def __init__(self, message: str, usage_count: int = 0) -> None:
        self.usage_count = usage_count
        super().__init__(message)


GENERIC_FIELD_TYPES = [
    ("text", "Text", "text", False, False, False, False),
    ("number", "Number", "number", False, True, True, False),
    ("date", "Date", "date", False, False, False, False),
    ("category", "Category", "category", True, False, False, False),
    ("boolean", "True/False", "boolean", False, False, False, False),
]

SUPPORTED_FIELD_TYPE_KEYS = {item[0] for item in GENERIC_FIELD_TYPES}
SUPPORTED_FIELD_TYPE_ORDER = {type_key: index for index, (type_key, *_rest) in enumerate(GENERIC_FIELD_TYPES)}

OBSOLETE_FIELD_TYPE_MESSAGE = "Unsupported field type. Choose Text, Number, Date, Category, or True/False."

def seed_field_types(db: Session) -> None:
    existing = {ft.type_key for ft in db.scalars(select(FieldType)).all()}
    for type_key, display_name, storage_kind, options, minmax, decimals, multiple in GENERIC_FIELD_TYPES:
        if type_key not in existing:
            db.add(
                FieldType(
                    type_key=type_key,
                    display_name=display_name,
                    storage_kind=storage_kind,
                    supports_options=options,
                    supports_min_max=minmax,
                    supports_decimal_places=decimals,
                    supports_multiple_values=multiple,
                    is_active=True,
                )
            )
        else:
            field_type = db.scalar(select(FieldType).where(FieldType.type_key == type_key))
            if field_type is not None:
                field_type.display_name = display_name
                field_type.storage_kind = storage_kind
                field_type.supports_options = options
                field_type.supports_min_max = minmax
                field_type.supports_decimal_places = decimals
                field_type.supports_multiple_values = multiple
                field_type.is_active = True


def list_field_types(db: Session) -> list[FieldType]:
    stmt = select(FieldType).where(FieldType.type_key.in_(SUPPORTED_FIELD_TYPE_KEYS))
    return sorted(db.scalars(stmt).all(), key=lambda item: SUPPORTED_FIELD_TYPE_ORDER[item.type_key])


def list_field_groups(db: Session) -> list[FieldGroup]:
    return list(db.scalars(select(FieldGroup).order_by(FieldGroup.display_order, FieldGroup.display_name)).all())


def create_field_group(db: Session, payload: FieldGroupCreate) -> FieldGroup:
    group = FieldGroup(**payload.model_dump())
    db.add(group)
    db.flush()
    write_metadata_log(
        db,
        entity_type="field_group",
        entity_id=group.id,
        entity_key=group.group_key,
        action="field_group_created",
        new_value=_group_snapshot(group),
    )
    db.commit()
    db.refresh(group)
    return group


def update_field_group(db: Session, group_id: UUID, payload: FieldGroupUpdate) -> FieldGroup:
    group = db.get(FieldGroup, group_id)
    if group is None:
        raise ValueError("Field group not found")
    old = _group_snapshot(group)
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(group, key, value)
    write_metadata_log(
        db,
        entity_type="field_group",
        entity_id=group.id,
        entity_key=group.group_key,
        action="field_group_updated",
        old_value=old,
        new_value=_group_snapshot(group),
    )
    db.commit()
    db.refresh(group)
    return group


def list_field_definitions(db: Session, include_inactive: bool = True) -> list[FieldDefinition]:
    stmt = (
        select(FieldDefinition)
        .options(
            selectinload(FieldDefinition.field_type),
            selectinload(FieldDefinition.field_group),
            selectinload(FieldDefinition.options),
        )
        .order_by(FieldDefinition.display_order, FieldDefinition.display_name)
    )
    if not include_inactive:
        stmt = stmt.where(FieldDefinition.is_active.is_(True))
    fields = list(db.scalars(stmt).all())
    for field in fields:
        field.usage_count = field_usage_count(db, field.id)
        for option in field.options:
            option.usage_count = option_usage_count(db, option.id)
    return fields


def create_field_definition(db: Session, payload: FieldDefinitionCreate) -> FieldDefinition:
    return create_field_definition_with_options(
        db, FieldDefinitionCreateWithOptions(field=payload, options=[])
    )


def create_field_definition_with_options(db: Session, payload: FieldDefinitionCreateWithOptions) -> FieldDefinition:
    field_type = db.get(FieldType, payload.field.field_type_id)
    if field_type is None or not field_type.is_active:
        raise ValueError("Active field type not found")
    if field_type.type_key not in SUPPORTED_FIELD_TYPE_KEYS:
        raise ValueError(OBSOLETE_FIELD_TYPE_MESSAGE)
    options = _validate_initial_options(field_type, payload.field.is_active, payload.options)
    try:
        field = FieldDefinition(**payload.field.model_dump())
        db.add(field)
        db.flush()
        write_metadata_log(
            db,
            entity_type="field_definition",
            entity_id=field.id,
            entity_key=field.field_key,
            action="field_created",
            new_value=_field_snapshot(field, field_type=field_type),
        )
        for index, option_payload in enumerate(options):
            option = FieldOption(
                field_definition_id=field.id,
                option_value=option_payload.option_value,
                display_label=option_payload.display_label,
                display_order=option_payload.display_order if option_payload.display_order is not None else index + 1,
                is_active=option_payload.is_active,
            )
            db.add(option)
            db.flush()
            write_metadata_log(
                db,
                entity_type="field_option",
                entity_id=option.id,
                entity_key=f"{field.field_key}:{option.option_value}",
                action="category_created",
                new_value=_option_snapshot(option, field),
            )
        db.commit()
        db.refresh(field)
        return field
    except Exception:
        db.rollback()
        raise


def update_field_definition(db: Session, field_id: UUID, payload: FieldDefinitionUpdate) -> FieldDefinition:
    field = db.get(FieldDefinition, field_id)
    if field is None:
        raise ValueError("Field not found")
    values = payload.model_dump(exclude_unset=True)
    if "field_type_id" in values:
        requested = db.get(FieldType, values["field_type_id"])
        if requested is None or requested.type_key not in SUPPORTED_FIELD_TYPE_KEYS:
            raise ValueError(OBSOLETE_FIELD_TYPE_MESSAGE)
    if "field_type_id" in values and values["field_type_id"] != field.field_type_id and field_has_values(db, field):
        raise ValueError("Field type cannot be changed after values exist. Deactivate and create a new field.")
    old = _field_snapshot(field)
    old_active = field.is_active
    for key, value in values.items():
        setattr(field, key, value)
    action = "field_updated"
    if "is_active" in values and values["is_active"] is not old_active:
        action = "field_activated" if values["is_active"] else "field_deactivated"
    write_metadata_log(
        db,
        entity_type="field_definition",
        entity_id=field.id,
        entity_key=field.field_key,
        action=action,
        old_value=old,
        new_value=_field_snapshot(field),
    )
    db.commit()
    db.refresh(field)
    return field


def list_field_options(db: Session, field_id: UUID) -> list[FieldOption]:
    stmt = select(FieldOption).where(FieldOption.field_definition_id == field_id).order_by(FieldOption.display_order)
    options = list(db.scalars(stmt).all())
    for option in options:
        option.usage_count = option_usage_count(db, option.id)
    return options


def create_field_option(db: Session, field_id: UUID, payload: FieldOptionCreate) -> FieldOption:
    field = _load_field_with_type(db, field_id)
    if field is None:
        raise ValueError("Field not found")
    if not field.field_type.supports_options:
        raise ValueError("This field type does not support category options.")
    _validate_option_uniqueness(db, field_id, payload.option_value, payload.display_label)
    order = payload.display_order
    if order is None:
        order = (db.scalar(select(func.max(FieldOption.display_order)).where(FieldOption.field_definition_id == field_id)) or 0) + 1
    try:
        option = FieldOption(
            field_definition_id=field_id,
            option_value=payload.option_value,
            display_label=payload.display_label,
            display_order=order,
            is_active=payload.is_active,
        )
        db.add(option)
        db.flush()
        write_metadata_log(
            db,
            entity_type="field_option",
            entity_id=option.id,
            entity_key=f"{field.field_key}:{option.option_value}",
            action="category_created",
            new_value=_option_snapshot(option, field),
        )
        db.commit()
        db.refresh(option)
        option.usage_count = 0
        return option
    except Exception:
        db.rollback()
        raise


def update_field_option(db: Session, option_id: UUID, payload: FieldOptionUpdate) -> FieldOption:
    option = db.get(FieldOption, option_id)
    if option is None:
        raise ValueError("Option not found")
    field = _load_field_with_type(db, option.field_definition_id)
    if field is None or not field.field_type.supports_options:
        raise ValueError("This field type does not support category options.")
    values = payload.model_dump(exclude_unset=True)
    if "display_label" in values:
        _validate_option_uniqueness(
            db,
            option.field_definition_id,
            option.option_value,
            values["display_label"],
            exclude_option_id=option.id,
        )
    old = _option_snapshot(option, field)
    old_active = option.is_active
    old_order = option.display_order
    for key, value in values.items():
        setattr(option, key, value)
    action = "category_updated"
    if "is_active" in values and values["is_active"] is not old_active:
        action = "category_activated" if values["is_active"] else "category_deactivated"
    elif "display_order" in values and values["display_order"] != old_order:
        action = "category_reordered"
    write_metadata_log(
        db,
        entity_type="field_option",
        entity_id=option.id,
        entity_key=f"{field.field_key}:{option.option_value}",
        action=action,
        old_value=old,
        new_value=_option_snapshot(option, field),
    )
    db.commit()
    db.refresh(option)
    option.usage_count = option_usage_count(db, option.id)
    return option


def delete_field_option(db: Session, option_id: UUID, confirmation: DeleteConfirmation | None = None) -> None:
    option = db.get(FieldOption, option_id)
    if option is None:
        raise ValueError("Option not found")
    field = _load_field_with_type(db, option.field_definition_id)
    if field is None:
        raise ValueError("Field not found")
    if confirmation is not None and confirmation.confirmation_text != option.display_label:
        raise ValueError("Confirmation text must exactly match the category display label.")
    usage = option_usage_count(db, option.id)
    if usage:
        raise MetadataConflictError(
            f"This category cannot be deleted because it is used by {usage} records. Deactivate it instead.",
            usage_count=usage,
        )
    old = _option_snapshot(option, field, usage_count=usage, confirmation_method="display_label")
    try:
        db.delete(option)
        write_metadata_log(
            db,
            entity_type="field_option",
            entity_id=option.id,
            entity_key=f"{field.field_key}:{option.option_value}",
            action="category_deleted",
            old_value=old,
        )
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise MetadataConflictError("This option cannot be deleted because it is referenced.") from exc


def delete_field_definition(db: Session, field_id: UUID, confirmation: DeleteConfirmation) -> None:
    field = _load_field_with_type(db, field_id)
    if field is None:
        raise ValueError("Field not found")
    if confirmation.confirmation_text != field.display_name:
        raise ValueError("Confirmation text must exactly match the field display name.")
    usage = field_usage_count(db, field.id)
    if usage:
        raise MetadataConflictError(
            f"This field cannot be permanently deleted because {usage} records contain data for it. Deactivate the field instead.",
            usage_count=usage,
        )
    option_count = db.scalar(
        select(func.count()).select_from(FieldOption).where(FieldOption.field_definition_id == field.id)
    ) or 0
    old = _field_snapshot(field, usage_count=usage, option_count=option_count, confirmation_method="display_name")
    try:
        db.execute(delete(FieldOption).where(FieldOption.field_definition_id == field.id))
        db.delete(field)
        write_metadata_log(
            db,
            entity_type="field_definition",
            entity_id=field.id,
            entity_key=field.field_key,
            action="field_deleted",
            old_value=old,
        )
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise MetadataConflictError("This field cannot be deleted because it is referenced.") from exc


def field_usage_count(db: Session, field_id: UUID) -> int:
    return db.scalar(
        select(func.count(func.distinct(RecordValue.record_id))).where(RecordValue.field_definition_id == field_id)
    ) or 0


def option_usage_count(db: Session, option_id: UUID) -> int:
    single = db.scalar(
        select(func.count(func.distinct(RecordValue.record_id))).where(RecordValue.single_option_id == option_id)
    ) or 0
    return int(single)


def field_usage(db: Session, field_id: UUID) -> dict:
    option_count = db.scalar(
        select(func.count()).select_from(FieldOption).where(FieldOption.field_definition_id == field_id)
    ) or 0
    return {"field_id": field_id, "record_count": field_usage_count(db, field_id), "option_count": option_count}


def option_usage(db: Session, option_id: UUID) -> dict:
    return {"option_id": option_id, "record_count": option_usage_count(db, option_id)}


def list_metadata_audit(
    db: Session, *, entity_type: str | None = None, entity_id: UUID | None = None
) -> list[MetadataChangeLog]:
    stmt = select(MetadataChangeLog).order_by(MetadataChangeLog.changed_at.desc())
    if entity_type:
        stmt = stmt.where(MetadataChangeLog.entity_type == entity_type)
    if entity_id:
        stmt = stmt.where(MetadataChangeLog.entity_id == entity_id)
    return list(db.scalars(stmt).all())


def write_metadata_log(
    db: Session,
    *,
    entity_type: str,
    entity_id: UUID | None,
    entity_key: str | None,
    action: str,
    old_value: dict | None = None,
    new_value: dict | None = None,
    changed_by: str = "local_user",
    change_source: str = "app",
) -> MetadataChangeLog:
    log = MetadataChangeLog(
        entity_type=entity_type,
        entity_id=entity_id,
        entity_key=entity_key,
        action=action,
        old_value_json=old_value,
        new_value_json=new_value,
        changed_by=changed_by,
        change_source=change_source,
    )
    db.add(log)
    return log


def _load_field_with_type(db: Session, field_id: UUID) -> FieldDefinition | None:
    return db.scalar(
        select(FieldDefinition)
        .where(FieldDefinition.id == field_id)
        .options(selectinload(FieldDefinition.field_type), selectinload(FieldDefinition.options))
    )


def _validate_initial_options(
    field_type: FieldType, field_is_active: bool, options: list[FieldOptionCreate]
) -> list[FieldOptionCreate]:
    if not field_type.supports_options:
        if options:
            raise ValueError("This field type does not support category options.")
        return []
    if field_is_active and not options:
        raise ValueError("At least one category option is required for an active categorical field.")
    values = [option.option_value for option in options]
    labels = [option.display_label.casefold() for option in options]
    if len(values) != len(set(values)):
        raise ValueError("Option values must be unique within the field.")
    if len(labels) != len(set(labels)):
        raise ValueError("Option display labels must be unique within the field.")
    return options


def _validate_option_uniqueness(
    db: Session,
    field_id: UUID,
    option_value: str,
    display_label: str,
    *,
    exclude_option_id: UUID | None = None,
) -> None:
    stmt = select(FieldOption).where(FieldOption.field_definition_id == field_id)
    if exclude_option_id is not None:
        stmt = stmt.where(FieldOption.id != exclude_option_id)
    options = list(db.scalars(stmt).all())
    if any(option.option_value == option_value for option in options):
        raise ValueError("Option value must be unique within the field.")
    label = display_label.casefold()
    if any(option.display_label.casefold() == label for option in options):
        raise ValueError("Option display label must be unique within the field.")


def _field_snapshot(
    field: FieldDefinition,
    *,
    field_type: FieldType | None = None,
    usage_count: int | None = None,
    option_count: int | None = None,
    confirmation_method: str | None = None,
) -> dict:
    resolved_type = field_type or getattr(field, "field_type", None)
    data = {
        "id": str(field.id),
        "field_key": field.field_key,
        "display_name": field.display_name,
        "field_type": resolved_type.type_key if resolved_type is not None else str(field.field_type_id),
        "field_group_id": str(field.field_group_id) if field.field_group_id else None,
        "is_required": field.is_required,
        "allow_null": field.allow_null,
        "is_active": field.is_active,
        "display_order": field.display_order,
        "show_in_table": field.show_in_table,
        "is_searchable": field.is_searchable,
        "is_filterable": field.is_filterable,
    }
    if usage_count is not None:
        data["usage_count"] = usage_count
    if option_count is not None:
        data["option_count"] = option_count
    if confirmation_method is not None:
        data["confirmation_method"] = confirmation_method
    return data


def _option_snapshot(
    option: FieldOption,
    field: FieldDefinition,
    *,
    usage_count: int | None = None,
    confirmation_method: str | None = None,
) -> dict:
    data = {
        "id": str(option.id),
        "field_definition_id": str(option.field_definition_id),
        "field_key": field.field_key,
        "option_value": option.option_value,
        "display_label": option.display_label,
        "display_order": option.display_order,
        "is_active": option.is_active,
    }
    if usage_count is not None:
        data["usage_count"] = usage_count
    if confirmation_method is not None:
        data["confirmation_method"] = confirmation_method
    return data


def _group_snapshot(group: FieldGroup) -> dict:
    return {
        "id": str(group.id),
        "group_key": group.group_key,
        "display_name": group.display_name,
        "description": group.description,
        "display_order": group.display_order,
        "is_active": group.is_active,
    }
