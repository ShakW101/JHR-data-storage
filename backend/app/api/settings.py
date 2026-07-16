from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.database.session import get_db
from app.integrations.openai.exceptions import OpenAIConfigurationError
from app.integrations.openai.service import OpenAISettingsService
from app.schemas.settings import (
    OpenAIKeySaveRequest,
    OpenAIStatusRead,
    OpenAITestResult,
    PdfStorageSettingsRead,
    PdfStorageSettingsUpdate,
    PdfStorageTestRequest,
    PdfStorageTestResult,
)
from app.services import pdf_storage_service

router = APIRouter(prefix="/settings", tags=["settings"])
openai_settings_service = OpenAISettingsService()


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


@router.get("/openai/status", response_model=OpenAIStatusRead)
def get_openai_status(db: Session = Depends(get_db)):
    return openai_settings_service.get_status(db)


@router.put("/openai/api-key", response_model=OpenAIStatusRead)
def save_openai_api_key(payload: OpenAIKeySaveRequest, db: Session = Depends(get_db)):
    try:
        return openai_settings_service.save_api_key(db, payload.api_key)
    except OpenAIConfigurationError as exc:
        raise _safe_openai_http_error(exc) from exc


@router.delete("/openai/api-key", response_model=OpenAIStatusRead)
def remove_openai_api_key(db: Session = Depends(get_db)):
    try:
        return openai_settings_service.remove_api_key(db)
    except OpenAIConfigurationError as exc:
        raise _safe_openai_http_error(exc) from exc


@router.post("/openai/test", response_model=OpenAITestResult)
def test_openai_api_key(db: Session = Depends(get_db)):
    try:
        return openai_settings_service.test_api_key(db)
    except OpenAIConfigurationError as exc:
        raise _safe_openai_http_error(exc) from exc


def _safe_openai_http_error(exc: OpenAIConfigurationError) -> HTTPException:
    status_code = 503 if exc.code == "OPENAI_SECURE_STORAGE_UNAVAILABLE" else 400
    return HTTPException(status_code=status_code, detail={"error_code": exc.code, "message": str(exc)})
