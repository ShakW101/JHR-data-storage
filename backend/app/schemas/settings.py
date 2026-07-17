from datetime import datetime

from pydantic import BaseModel, Field, field_validator

from app.ai.prompt_settings_service import AI_CUSTOM_INSTRUCTIONS_MAX_LENGTH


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
