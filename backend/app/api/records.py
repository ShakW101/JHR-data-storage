import json
from uuid import UUID

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from pydantic import ValidationError
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.schemas.records import (
    AuditLogRead,
    BulkPermanentDeletionResult,
    DeletedRecordListResponse,
    PdfStatusRead,
    PermanentDeletionResult,
    RecordCreate,
    RecordFilter,
    RecordDetail,
    RecordListResponse,
    RecordUpdate,
)
from app.services.deleted_record_service import PermanentRecordDeletionError, permanent_record_deletion_service
from app.services import pdf_storage_service
from app.services import record_service
from app.validation.engine import ValidationFailure

router = APIRouter(prefix="/records", tags=["records"])


@router.get("", response_model=RecordListResponse)
def records(
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=200),
    search: str | None = None,
    filters: str | None = None,
    include_deleted: bool = False,
    db: Session = Depends(get_db),
):
    try:
        parsed_filters = _parse_record_filters(filters)
        return record_service.list_records(
            db, page=page, page_size=page_size, search=search, filters=parsed_filters, include_deleted=include_deleted
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail={"error_code": "INVALID_RECORD_FILTER", "message": str(exc)}) from exc


@router.post("", response_model=RecordDetail)
def create(payload: RecordCreate, db: Session = Depends(get_db)):
    try:
        record = record_service.create_record(db, payload)
        return _detail(db, record.id)
    except ValidationFailure as exc:
        raise HTTPException(status_code=422, detail=[err.model_dump() for err in exc.errors]) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/deleted", response_model=DeletedRecordListResponse)
def deleted_records(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    search: str | None = None,
    sort: str = Query("deleted_at", pattern="^(record_identifier|deleted_at|expires_at)$"),
    direction: str = Query("desc", pattern="^(asc|desc)$"),
    db: Session = Depends(get_db),
):
    return record_service.list_deleted_records(
        db,
        page=page,
        page_size=page_size,
        search=search,
        sort=sort,
        direction=direction,
    )


@router.delete("/deleted", response_model=BulkPermanentDeletionResult)
def permanently_delete_all_deleted_records(db: Session = Depends(get_db)):
    return permanent_record_deletion_service.delete_all_deleted(db)


@router.get("/deleted/{record_id}", response_model=RecordDetail)
def deleted_detail(record_id: UUID, db: Session = Depends(get_db)):
    try:
        record_service.get_deleted_record(db, record_id)
        return _detail(db, record_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail={"error_code": "deleted_record_not_found", "message": str(exc)}) from exc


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
    try:
        record_service.soft_delete_record(db, record_id)
        return _detail(db, record_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail={"error_code": "record_not_found", "message": str(exc)}) from exc


@router.post("/{record_id}/restore", response_model=RecordDetail)
def restore(record_id: UUID, db: Session = Depends(get_db)):
    record_service.restore_record(db, record_id)
    return _detail(db, record_id)


@router.delete("/{record_id}/permanent", response_model=PermanentDeletionResult)
def permanently_delete_record(record_id: UUID, db: Session = Depends(get_db)):
    try:
        return permanent_record_deletion_service.delete_one(db, record_id)
    except PermanentRecordDeletionError as exc:
        status_code = 404 if exc.code == "record_not_found" else 409
        raise HTTPException(status_code=status_code, detail={"error_code": exc.code, "message": str(exc)}) from exc


@router.post("/{record_id}/pdf", response_model=PdfStatusRead)
def store_pdf(record_id: UUID, file: UploadFile = File(...), db: Session = Depends(get_db)):
    try:
        record = pdf_storage_service.store_pdf(db, record_id, file)
        return pdf_storage_service.pdf_status(record, root=pdf_storage_service.get_storage_directory(db).path)
    except pdf_storage_service.PdfStorageError as exc:
        status_code = 404 if exc.code == "record_not_found" else 400
        raise HTTPException(status_code=status_code, detail={"error_code": exc.code, "message": str(exc)}) from exc


@router.get("/{record_id}/pdf", response_model=PdfStatusRead)
def pdf_status(record_id: UUID, db: Session = Depends(get_db)):
    record = record_service.get_record(db, record_id)
    return pdf_storage_service.pdf_status(record, root=pdf_storage_service.get_storage_directory(db).path)


@router.get("/{record_id}/pdf/content")
def pdf_content(record_id: UUID, db: Session = Depends(get_db)):
    try:
        path = pdf_storage_service.content_path(db, record_id)
    except pdf_storage_service.PdfStorageError as exc:
        raise HTTPException(status_code=404, detail={"error_code": exc.code, "message": str(exc)}) from exc
    return FileResponse(path, media_type="application/pdf", filename=path.name, content_disposition_type="inline")


@router.post("/{record_id}/pdf/open-system", status_code=204)
def open_pdf_system(record_id: UUID, db: Session = Depends(get_db)):
    try:
        pdf_storage_service.open_system_reader(db, record_id)
    except pdf_storage_service.PdfStorageError as exc:
        raise HTTPException(status_code=400, detail={"error_code": exc.code, "message": str(exc)}) from exc


@router.delete("/{record_id}/pdf", response_model=RecordDetail)
def clear_pdf(record_id: UUID, db: Session = Depends(get_db)):
    try:
        pdf_storage_service.remove_pdf(db, record_id)
    except pdf_storage_service.PdfStorageError as exc:
        raise HTTPException(status_code=400, detail={"error_code": exc.code, "message": str(exc)}) from exc
    return _detail(db, record_id)


@router.get("/{record_id}/audit", response_model=list[AuditLogRead])
def audit(record_id: UUID, db: Session = Depends(get_db)):
    return record_service.list_audit(db, record_id)


def _detail(db: Session, record_id: UUID) -> RecordDetail:
    record = record_service.get_record(db, record_id)
    fields = record_service.load_fields_by_id(db)
    try:
        storage_root = pdf_storage_service.get_storage_directory(db).path
    except Exception:
        storage_root = None
    item = record_service.record_payload(record, fields, storage_root=storage_root)
    return RecordDetail(**item.model_dump(), deleted_at=record.deleted_at, version=record.version)


def _parse_record_filters(raw: str | None) -> list[RecordFilter]:
    if not raw:
        return []
    try:
        decoded = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError("Record filters must be valid JSON.") from exc
    if not isinstance(decoded, list):
        raise ValueError("Record filters must be a JSON array.")
    try:
        return [RecordFilter.model_validate(item) for item in decoded]
    except ValidationError as exc:
        raise ValueError("Record filters are not valid.") from exc
