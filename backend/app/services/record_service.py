from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any
from uuid import UUID

from sqlalchemy import Select, exists, func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.models.audit import RecordChangeLog
from app.models.metadata import FieldDefinition
from app.models.records import Record, RecordValue
from app.schemas.records import (
    DeletedRecordListItem,
    DeletedRecordListResponse,
    FieldValueInput,
    RecordFilter,
    RecordCreate,
    RecordListItem,
    RecordListResponse,
    RecordUpdate,
)
from app.services.audit_service import write_record_log
from app.services.deleted_record_service import deleted_record_retention_service
from app.services.pdf_storage_service import get_storage_directory, pdf_status
from app.utils.numbers import format_decimal
from app.validation.engine import MetadataValidator, NormalizedValue


def _values_map(inputs: list[FieldValueInput]) -> dict[str, Any]:
    return {item.field_key: item.value for item in inputs}


def _next_identifier(db: Session) -> str:
    count = db.scalar(select(func.count()).select_from(Record)) or 0
    return f"JHR-{count + 1:04d}"


def _serialize_record_value(rv: RecordValue, field: FieldDefinition) -> Any:
    kind = field.field_type.storage_kind
    if kind == "number":
        if rv.number_value is None:
            return None
        return format_decimal(rv.number_value)
    if kind == "boolean":
        return rv.boolean_value
    if kind == "date":
        return rv.date_value.isoformat() if rv.date_value else None
    if kind == "category":
        option = rv.single_option_id
        for configured in field.options:
            if configured.id == option:
                return configured.display_label
        return None
    return rv.text_value


def record_payload(record: Record, fields: dict[UUID, FieldDefinition], *, storage_root: Path | None = None) -> RecordListItem:
    values: dict[str, Any] = {}
    for rv in record.values:
        field = fields.get(rv.field_definition_id)
        if field is not None:
            values[field.field_key] = _serialize_record_value(rv, field)
    return RecordListItem(
        id=record.id,
        record_identifier=record.record_identifier,
        pdf_status=pdf_status(record, root=storage_root),
        is_deleted=record.is_deleted,
        created_at=record.created_at,
        updated_at=record.updated_at,
        values=values,
    )


def load_fields_by_id(db: Session) -> dict[UUID, FieldDefinition]:
    stmt = select(FieldDefinition).options(
        selectinload(FieldDefinition.field_type),
        selectinload(FieldDefinition.options),
    )
    return {field.id: field for field in db.scalars(stmt).all()}


def list_records(
    db: Session,
    *,
    page: int = 1,
    page_size: int = 25,
    search: str | None = None,
    filters: list[RecordFilter] | None = None,
    include_deleted: bool = False,
) -> RecordListResponse:
    stmt: Select[tuple[Record]] = select(Record).options(selectinload(Record.values))
    count_stmt = select(func.count()).select_from(Record)
    if not include_deleted:
        stmt = stmt.where(Record.is_deleted.is_(False))
        count_stmt = count_stmt.where(Record.is_deleted.is_(False))
    if search:
        term = f"%{search.strip()}%"
        stmt = stmt.where(or_(Record.record_identifier.ilike(term), Record.pdf_path.ilike(term)))
        count_stmt = count_stmt.where(or_(Record.record_identifier.ilike(term), Record.pdf_path.ilike(term)))
    for criterion in _validated_effective_filters(db, filters or []):
        stmt = stmt.where(criterion)
        count_stmt = count_stmt.where(criterion)
    total = db.scalar(count_stmt) or 0
    records = list(
        db.scalars(
            stmt.order_by(Record.record_identifier).offset((page - 1) * page_size).limit(page_size)
        ).all()
    )
    fields = load_fields_by_id(db)
    try:
        storage_root = get_storage_directory(db).path
    except Exception:
        storage_root = None
    return RecordListResponse(
        items=[record_payload(record, fields, storage_root=storage_root) for record in records],
        total=total,
        page=page,
        page_size=page_size,
    )


def _validated_effective_filters(db: Session, filters: list[RecordFilter]):
    fields = {
        field.field_key: field
        for field in db.scalars(
            select(FieldDefinition).options(selectinload(FieldDefinition.field_type), selectinload(FieldDefinition.options))
        ).all()
    }
    seen: set[str] = set()
    criteria = []
    for item in filters:
        field = fields.get(item.field_key)
        if field is None or not field.is_active:
            raise ValueError(f"Unknown or inactive filter field: {item.field_key}")
        if field.field_key in seen:
            raise ValueError(f"Duplicate filter for field: {field.field_key}")
        seen.add(field.field_key)
        kind = field.field_type.storage_kind
        if item.field_type != kind:
            raise ValueError(f"Filter type for {field.display_name} does not match metadata.")
        if kind == "date":
            raise ValueError("Date fields cannot be filtered.")
        if kind == "text":
            criterion = _text_filter(field, item)
        elif kind == "number":
            criterion = _number_filter(field, item)
        elif kind == "category":
            criterion = _category_filter(field, item)
        elif kind == "boolean":
            criterion = _boolean_filter(field, item)
        else:
            raise ValueError(f"Unsupported filter type: {kind}")
        if criterion is not None:
            criteria.append(criterion)
    return criteria


def _text_filter(field: FieldDefinition, item: RecordFilter):
    if item.operator not in (None, "contains"):
        raise ValueError(f"Unsupported text filter operator for {field.display_name}.")
    value = "" if item.value is None else str(item.value).strip()
    if not value:
        return None
    return exists(
        select(RecordValue.id).where(
            RecordValue.record_id == Record.id,
            RecordValue.field_definition_id == field.id,
            RecordValue.text_value.is_not(None),
            RecordValue.text_value.ilike(f"%{_escape_like(value)}%", escape="\\"),
        )
    )


def _number_filter(field: FieldDefinition, item: RecordFilter):
    minimum = _parse_optional_decimal(item.minimum, field.display_name, "minimum")
    maximum = _parse_optional_decimal(item.maximum, field.display_name, "maximum")
    if minimum is None and maximum is None:
        return None
    if minimum is not None and maximum is not None and minimum > maximum:
        raise ValueError(f"Minimum cannot be greater than maximum for {field.display_name}.")
    conditions = [
        RecordValue.record_id == Record.id,
        RecordValue.field_definition_id == field.id,
        RecordValue.number_value.is_not(None),
    ]
    if minimum is not None:
        conditions.append(RecordValue.number_value >= minimum)
    if maximum is not None:
        conditions.append(RecordValue.number_value <= maximum)
    return exists(select(RecordValue.id).where(*conditions))


def _category_filter(field: FieldDefinition, item: RecordFilter):
    if not item.values:
        return None
    allowed = {option.option_value: option.id for option in field.options if option.is_active}
    unknown = [value for value in item.values if value not in allowed]
    if unknown:
        raise ValueError(f"Invalid category option for {field.display_name}.")
    option_ids = [allowed[value] for value in item.values]
    return exists(
        select(RecordValue.id).where(
            RecordValue.record_id == Record.id,
            RecordValue.field_definition_id == field.id,
            RecordValue.single_option_id.in_(option_ids),
        )
    )


def _boolean_filter(field: FieldDefinition, item: RecordFilter):
    if item.value is None or item.value == "":
        return None
    if not isinstance(item.value, bool):
        raise ValueError(f"Boolean filter for {field.display_name} must be true or false.")
    return exists(
        select(RecordValue.id).where(
            RecordValue.record_id == Record.id,
            RecordValue.field_definition_id == field.id,
            RecordValue.boolean_value.is_(item.value),
        )
    )


def _parse_optional_decimal(value: str | None, display_name: str, label: str) -> Decimal | None:
    if value is None or str(value).strip() == "":
        return None
    try:
        return Decimal(str(value).strip())
    except InvalidOperation as exc:
        raise ValueError(f"Invalid {label} number for {display_name}.") from exc


def _escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def list_deleted_records(
    db: Session,
    *,
    page: int = 1,
    page_size: int = 20,
    search: str | None = None,
    sort: str = "deleted_at",
    direction: str = "desc",
) -> DeletedRecordListResponse:
    deleted_record_retention_service.purge_expired_records(db)
    stmt: Select[tuple[Record]] = select(Record).options(selectinload(Record.values)).where(Record.is_deleted.is_(True))
    count_stmt = select(func.count()).select_from(Record).where(Record.is_deleted.is_(True))
    if search:
        term = f"%{search.strip()}%"
        stmt = stmt.where(or_(Record.record_identifier.ilike(term), Record.pdf_original_filename.ilike(term)))
        count_stmt = count_stmt.where(or_(Record.record_identifier.ilike(term), Record.pdf_original_filename.ilike(term)))

    order_column = {
        "record_identifier": Record.record_identifier,
        "deleted_at": Record.deleted_at,
        "expires_at": Record.deleted_at,
    }.get(sort, Record.deleted_at)
    order_expr = order_column.asc() if direction == "asc" else order_column.desc()
    total = db.scalar(count_stmt) or 0
    records = list(
        db.scalars(
            stmt.order_by(order_expr, Record.record_identifier).offset((page - 1) * page_size).limit(page_size)
        ).all()
    )
    fields = load_fields_by_id(db)
    summary_fields = _summary_fields(fields)
    try:
        storage_root = get_storage_directory(db).path
    except Exception:
        storage_root = None
    return DeletedRecordListResponse(
        items=[
            deleted_record_payload(record, fields, summary_fields, storage_root=storage_root)
            for record in records
            if record.deleted_at is not None
        ],
        total=total,
        page=page,
        page_size=page_size,
    )


def deleted_record_payload(
    record: Record,
    fields: dict[UUID, FieldDefinition],
    summary_fields: list[FieldDefinition],
    *,
    storage_root: Path | None = None,
) -> DeletedRecordListItem:
    if record.deleted_at is None:
        raise ValueError("Deleted record is missing its deletion timestamp.")
    value_payload = record_payload(record, fields, storage_root=storage_root)
    expiry = deleted_record_retention_service.get_expiry_status(record.deleted_at)
    return DeletedRecordListItem(
        id=record.id,
        record_identifier=record.record_identifier,
        pdf_status=value_payload.pdf_status,
        deleted_at=record.deleted_at,
        expires_at=expiry.expires_at,
        days_remaining=expiry.days_remaining,
        is_expired=expiry.is_expired,
        summary_values={
            field.field_key: value_payload.values.get(field.field_key)
            for field in summary_fields
            if field.field_key in value_payload.values
        },
    )


def _summary_fields(fields: dict[UUID, FieldDefinition]) -> list[FieldDefinition]:
    return sorted(
        [field for field in fields.values() if field.is_active and field.show_in_table],
        key=lambda item: (
            item.field_group.display_order if item.field_group else 999999,
            item.display_order,
            item.display_name,
        ),
    )[:3]


def get_deleted_record(db: Session, record_id: UUID) -> Record:
    record = get_record(db, record_id)
    if not record.is_deleted:
        raise ValueError("Record is not deleted")
    return record


def get_record(db: Session, record_id: UUID) -> Record:
    stmt = (
        select(Record)
        .where(Record.id == record_id)
        .options(selectinload(Record.values))
    )
    record = db.scalar(stmt)
    if record is None:
        raise ValueError("Record not found")
    return record


def create_record(db: Session, payload: RecordCreate, *, change_source: str = "app") -> Record:
    normalized = MetadataValidator(db).validate_payload(
        _values_map(payload.values), require_required_fields=True, allow_inactive_fields=False
    )
    record = Record(record_identifier=payload.record_identifier or _next_identifier(db))
    db.add(record)
    db.flush()
    write_record_log(db, record_id=record.id, action="record_created", new_value=record.record_identifier, change_source=change_source)
    if payload.ai_assisted:
        write_record_log(
            db,
            record_id=record.id,
            action="record_created_after_ai_assistance",
            new_value={
                "metadata_revision": payload.ai_metadata_revision,
                "prompt_sha256": payload.ai_prompt_sha256,
                "model": payload.ai_model,
            },
            change_source="ai_extraction",
        )
    _apply_values(db, record, normalized, change_source=change_source)
    db.commit()
    db.refresh(record)
    return record


def update_record(db: Session, record_id: UUID, payload: RecordUpdate) -> Record:
    record = get_record(db, record_id)
    if payload.version is not None and payload.version != record.version:
        raise ValueError("Record has been changed by another process. Reload before saving.")
    normalized = MetadataValidator(db).validate_payload(
        _values_map(payload.values), require_required_fields=False, allow_inactive_fields=False
    )
    _apply_values(db, record, normalized, change_source="app")
    record.version += 1
    db.commit()
    db.refresh(record)
    return record


def _current_value(rv: RecordValue | None, field: FieldDefinition) -> Any:
    if rv is None:
        return None
    return _serialize_record_value(rv, field)


def _apply_values(db: Session, record: Record, values: list[NormalizedValue], *, change_source: str) -> None:
    existing = {rv.field_definition_id: rv for rv in record.values}
    for item in values:
        old = existing.get(item.field.id)
        old_value = _current_value(old, item.field)
        if item.is_clear:
            if old is not None:
                db.delete(old)
                write_record_log(
                    db,
                    record_id=record.id,
                    field_definition_id=item.field.id,
                    action="value_cleared",
                    old_value=old_value,
                    change_source=change_source,
                )
            continue
        new_rv = old or RecordValue(record_id=record.id, field_definition_id=item.field.id)
        _clear_storage(db, new_rv)
        if old is None:
            db.add(new_rv)
        db.flush()
        _set_storage(db, new_rv, item)
        db.flush()
        new_value = _current_value(new_rv, item.field)
        if old is None:
            write_record_log(
                db,
                record_id=record.id,
                field_definition_id=item.field.id,
                action="value_created",
                new_value=new_value,
                change_source=change_source,
            )
        elif old_value != new_value:
            write_record_log(
                db,
                record_id=record.id,
                field_definition_id=item.field.id,
                action="value_updated",
                old_value=old_value,
                new_value=new_value,
                change_source=change_source,
            )


def _clear_storage(db: Session, rv: RecordValue) -> None:
    rv.text_value = None
    rv.number_value = None
    rv.boolean_value = None
    rv.date_value = None
    rv.single_option_id = None


def _set_storage(db: Session, rv: RecordValue, item: NormalizedValue) -> None:
    kind = item.storage_kind
    if kind == "text":
        rv.text_value = item.value
    elif kind == "number":
        rv.number_value = item.value
    elif kind == "boolean":
        rv.boolean_value = item.value
    elif kind == "date":
        rv.date_value = item.value
    elif kind == "category":
        rv.single_option_id = item.option_ids[0] if item.option_ids else None


def soft_delete_record(db: Session, record_id: UUID) -> Record:
    record = get_record(db, record_id)
    if not record.is_deleted:
        record.is_deleted = True
        record.deleted_at = datetime.now(UTC)
        record.version += 1
        write_record_log(db, record_id=record.id, action="record_soft_deleted")
        db.commit()
    return record


def restore_record(db: Session, record_id: UUID) -> Record:
    record = get_record(db, record_id)
    if record.is_deleted:
        record.is_deleted = False
        record.deleted_at = None
        record.version += 1
        write_record_log(db, record_id=record.id, action="record_restored")
        db.commit()
    return record


def list_audit(db: Session, record_id: UUID) -> list[RecordChangeLog]:
    return list(
        db.scalars(
            select(RecordChangeLog)
            .where(RecordChangeLog.record_id == record_id)
            .order_by(RecordChangeLog.changed_at.desc())
        ).all()
    )
