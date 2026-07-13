from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import Select, delete, func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.models.audit import RecordChangeLog
from app.models.metadata import FieldDefinition, FieldOption
from app.models.records import Record, RecordValue, RecordValueOption
from app.schemas.records import FieldValueInput, RecordCreate, RecordListItem, RecordListResponse, RecordUpdate
from app.services.audit_service import write_record_log
from app.validation.engine import MetadataValidator, NormalizedValue


def _values_map(inputs: list[FieldValueInput]) -> dict[str, Any]:
    return {item.field_key: item.value for item in inputs}


def _next_identifier(db: Session) -> str:
    count = db.scalar(select(func.count()).select_from(Record)) or 0
    return f"JHR-{count + 1:04d}"


def _serialize_record_value(rv: RecordValue, field: FieldDefinition) -> Any:
    kind = field.field_type.storage_kind
    if kind == "integer":
        return rv.integer_value
    if kind == "decimal":
        return float(rv.decimal_value) if rv.decimal_value is not None else None
    if kind == "boolean":
        return rv.boolean_value
    if kind == "date":
        return rv.date_value.isoformat() if rv.date_value else None
    if kind == "single_option":
        option = rv.single_option_id
        for configured in field.options:
            if configured.id == option:
                return configured.display_label
        return None
    if kind == "multiple_options":
        option_ids = {item.field_option_id for item in rv.options}
        return [opt.display_label for opt in field.options if opt.id in option_ids]
    return rv.text_value


def record_payload(record: Record, fields: dict[UUID, FieldDefinition]) -> RecordListItem:
    values: dict[str, Any] = {}
    for rv in record.values:
        field = fields.get(rv.field_definition_id)
        if field is not None:
            values[field.field_key] = _serialize_record_value(rv, field)
    return RecordListItem(
        id=record.id,
        record_identifier=record.record_identifier,
        pdf_path=record.pdf_path,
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
    include_deleted: bool = False,
) -> RecordListResponse:
    stmt: Select[tuple[Record]] = select(Record).options(
        selectinload(Record.values).selectinload(RecordValue.options)
    )
    count_stmt = select(func.count()).select_from(Record)
    if not include_deleted:
        stmt = stmt.where(Record.is_deleted.is_(False))
        count_stmt = count_stmt.where(Record.is_deleted.is_(False))
    if search:
        term = f"%{search.strip()}%"
        stmt = stmt.where(or_(Record.record_identifier.ilike(term), Record.pdf_path.ilike(term)))
        count_stmt = count_stmt.where(or_(Record.record_identifier.ilike(term), Record.pdf_path.ilike(term)))
    total = db.scalar(count_stmt) or 0
    records = list(
        db.scalars(
            stmt.order_by(Record.record_identifier).offset((page - 1) * page_size).limit(page_size)
        ).all()
    )
    fields = load_fields_by_id(db)
    return RecordListResponse(
        items=[record_payload(record, fields) for record in records],
        total=total,
        page=page,
        page_size=page_size,
    )


def get_record(db: Session, record_id: UUID) -> Record:
    stmt = (
        select(Record)
        .where(Record.id == record_id)
        .options(selectinload(Record.values).selectinload(RecordValue.options))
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
    rv.integer_value = None
    rv.decimal_value = None
    rv.boolean_value = None
    rv.date_value = None
    rv.single_option_id = None
    if rv.id is not None:
        db.execute(delete(RecordValueOption).where(RecordValueOption.record_value_id == rv.id))
    rv.options = []


def _set_storage(db: Session, rv: RecordValue, item: NormalizedValue) -> None:
    kind = item.storage_kind
    if kind == "text":
        rv.text_value = item.value
    elif kind == "integer":
        rv.integer_value = item.value
    elif kind == "decimal":
        rv.decimal_value = item.value
    elif kind == "boolean":
        rv.boolean_value = item.value
    elif kind == "date":
        rv.date_value = item.value
    elif kind == "single_option":
        rv.single_option_id = item.option_ids[0] if item.option_ids else None
    elif kind == "multiple_options":
        db.flush()
        for option_id in item.option_ids or []:
            rv.options.append(RecordValueOption(record_value_id=rv.id, field_option_id=option_id))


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


def update_pdf_path(db: Session, record_id: UUID, pdf_path: str) -> Record:
    record = get_record(db, record_id)
    action = "pdf_path_selected" if not record.pdf_path else "pdf_path_replaced"
    old = record.pdf_path
    record.pdf_path = pdf_path
    record.version += 1
    write_record_log(db, record_id=record.id, action=action, old_value=old, new_value=pdf_path)
    db.commit()
    db.refresh(record)
    return record


def clear_pdf_path(db: Session, record_id: UUID) -> Record:
    record = get_record(db, record_id)
    old = record.pdf_path
    record.pdf_path = None
    record.version += 1
    write_record_log(db, record_id=record.id, action="pdf_path_cleared", old_value=old)
    db.commit()
    db.refresh(record)
    return record


def list_audit(db: Session, record_id: UUID) -> list[RecordChangeLog]:
    return list(
        db.scalars(
            select(RecordChangeLog)
            .where(RecordChangeLog.record_id == record_id)
            .order_by(RecordChangeLog.changed_at.desc())
        ).all()
    )
