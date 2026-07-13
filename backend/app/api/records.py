from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.schemas.records import (
    AuditLogRead,
    PdfPathUpdate,
    RecordCreate,
    RecordDetail,
    RecordListResponse,
    RecordUpdate,
)
from app.services import record_service
from app.validation.engine import ValidationFailure

router = APIRouter(prefix="/records", tags=["records"])


@router.get("", response_model=RecordListResponse)
def records(
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=200),
    search: str | None = None,
    include_deleted: bool = False,
    db: Session = Depends(get_db),
):
    return record_service.list_records(
        db, page=page, page_size=page_size, search=search, include_deleted=include_deleted
    )


@router.post("", response_model=RecordDetail)
def create(payload: RecordCreate, db: Session = Depends(get_db)):
    try:
        record = record_service.create_record(db, payload)
        return _detail(db, record.id)
    except ValidationFailure as exc:
        raise HTTPException(status_code=422, detail=[err.model_dump() for err in exc.errors]) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/{record_id}", response_model=RecordDetail)
def detail(record_id: UUID, db: Session = Depends(get_db)):
    return _detail(db, record_id)


@router.patch("/{record_id}", response_model=RecordDetail)
def update(record_id: UUID, payload: RecordUpdate, db: Session = Depends(get_db)):
    try:
        record_service.update_record(db, record_id, payload)
        return _detail(db, record_id)
    except ValidationFailure as exc:
        raise HTTPException(status_code=422, detail=[err.model_dump() for err in exc.errors]) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/{record_id}/soft-delete", response_model=RecordDetail)
def soft_delete(record_id: UUID, db: Session = Depends(get_db)):
    record_service.soft_delete_record(db, record_id)
    return _detail(db, record_id)


@router.post("/{record_id}/restore", response_model=RecordDetail)
def restore(record_id: UUID, db: Session = Depends(get_db)):
    record_service.restore_record(db, record_id)
    return _detail(db, record_id)


@router.put("/{record_id}/pdf", response_model=RecordDetail)
def update_pdf(record_id: UUID, payload: PdfPathUpdate, db: Session = Depends(get_db)):
    record_service.update_pdf_path(db, record_id, payload.pdf_path)
    return _detail(db, record_id)


@router.delete("/{record_id}/pdf", response_model=RecordDetail)
def clear_pdf(record_id: UUID, db: Session = Depends(get_db)):
    record_service.clear_pdf_path(db, record_id)
    return _detail(db, record_id)


@router.get("/{record_id}/audit", response_model=list[AuditLogRead])
def audit(record_id: UUID, db: Session = Depends(get_db)):
    return record_service.list_audit(db, record_id)


def _detail(db: Session, record_id: UUID) -> RecordDetail:
    record = record_service.get_record(db, record_id)
    fields = record_service.load_fields_by_id(db)
    item = record_service.record_payload(record, fields)
    return RecordDetail(**item.model_dump(), deleted_at=record.deleted_at, version=record.version)
