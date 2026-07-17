from datetime import datetime

from pydantic import BaseModel, Field, field_validator

from app.ai.prompt_settings_service import AI_CUSTOM_INSTRUCTIONS_MAX_LENGTH

CSV_BACKUP_FREQUENCY_OPTIONS = {
    "never": "Never",
    "daily": "Daily",
    "every_3_days": "Every 3 days",
    "weekly": "Weekly",
    "monthly": "Monthly",
}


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


class CsvBackupSettingsRead(BaseModel):
    backup_directory: str = r"D:\Lepto Research Backups"
    backup_frequency: str = "never"
    frequency_options: dict[str, str] = CSV_BACKUP_FREQUENCY_OPTIONS
    last_successful_backup_at: datetime | None = None


class CsvBackupSettingsUpdate(BaseModel):
    backup_directory: str | None = Field(default=None, min_length=1)
    backup_frequency: str | None = None


class CsvBackupTestRequest(BaseModel):
    backup_directory: str = Field(min_length=1)


class CsvBackupTestResult(BaseModel):
    status: str
    canonical_path: str | None = None
    can_write: bool = False
    message: str


class CsvBackupRunResult(BaseModel):
    filename: str
    path: str
    destination_folder: str
    created_at: datetime
    record_count: int
    field_count: int
    trigger_type: str
    settings: CsvBackupSettingsRead


class OpenAIStatusRead(BaseModel):
    configured: bool
    masked_key: str | None = None
    last_four: str | None = None
    configured_at: datetime | None = None
    last_replaced_at: datetime | None = None
    last_tested_at: datetime | None = None
    test_status: str
    last_test_error: str | None = None
    last_test_error_code: str | None = None
    secure_storage_available: bool
    warning: str | None = None


class OpenAIKeySaveRequest(BaseModel):
    api_key: str = Field(max_length=4096)

    @field_validator("api_key")
    @classmethod
    def validate_api_key(cls, value: str) -> str:
        trimmed = value.strip()
        if not trimmed:
            raise ValueError("An OpenAI API key is required.")
        return trimmed


class OpenAITestResult(BaseModel):
    success: bool
    tested_at: datetime
    error_code: str | None = None
    message: str
    status: OpenAIStatusRead


class AIPromptCustomInstructionsRead(BaseModel):
    custom_instructions: str | None = None
    enabled: bool
    updated_at: datetime | None = None
    max_length: int
    custom_instructions_revision: int
    custom_instructions_sha256: str | None = None
    prompt_regeneration_required: bool = False


class AIPromptCustomInstructionsUpdate(BaseModel):
    custom_instructions: str = Field(max_length=AI_CUSTOM_INSTRUCTIONS_MAX_LENGTH)
