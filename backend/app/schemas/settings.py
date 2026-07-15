from datetime import datetime

from pydantic import BaseModel, Field


class PdfStorageSettingsRead(BaseModel):
    pdf_storage_directory: str
    max_pdf_size_bytes: int
    status: str
    message: str
    stored_pdf_count: int = 0
    can_write: bool = False
    updated_at: datetime | None = None


class PdfStorageSettingsUpdate(BaseModel):
    pdf_storage_directory: str = Field(min_length=1)


class PdfStorageTestRequest(BaseModel):
    pdf_storage_directory: str = Field(min_length=1)


class PdfStorageTestResult(BaseModel):
    status: str
    canonical_path: str | None = None
    can_write: bool = False
    message: str
