from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.database.session import get_db
from app.schemas.settings import (
    PdfStorageSettingsRead,
    PdfStorageSettingsUpdate,
    PdfStorageTestRequest,
    PdfStorageTestResult,
)
from app.services import pdf_storage_service

router = APIRouter(prefix="/settings", tags=["settings"])


@router.get("/pdf-storage", response_model=PdfStorageSettingsRead)
def get_pdf_storage(db: Session = Depends(get_db)):
    result, root = pdf_storage_service.storage_status(db)
    return PdfStorageSettingsRead(
        pdf_storage_directory=str(root.path),
        max_pdf_size_bytes=get_settings().max_pdf_size_bytes,
        status=result.status,
        message=result.message,
        stored_pdf_count=pdf_storage_service.managed_pdf_count(db),
        can_write=result.can_write,
        updated_at=root.setting.updated_at if root.setting else None,
    )


@router.put("/pdf-storage", response_model=PdfStorageSettingsRead)
def update_pdf_storage(payload: PdfStorageSettingsUpdate, db: Session = Depends(get_db)):
    try:
        pdf_storage_service.set_storage_directory(db, payload.pdf_storage_directory)
    except pdf_storage_service.PdfStorageError as exc:
        raise HTTPException(status_code=400, detail={"error_code": exc.code, "message": str(exc)}) from exc
    return get_pdf_storage(db)


@router.post("/pdf-storage/test", response_model=PdfStorageTestResult)
def test_pdf_storage(payload: PdfStorageTestRequest):
    return pdf_storage_service.validate_storage_directory(payload.pdf_storage_directory, create=True)
