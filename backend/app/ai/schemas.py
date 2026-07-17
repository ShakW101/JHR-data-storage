from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel


class ExtractionPromptMetrics(BaseModel):
    character_count: int
    byte_count: int
    group_count: int
    field_count: int
    category_option_count: int


class GeneratedExtractionPrompt(BaseModel):
    prompt: str
    generated_at: datetime
    metadata_revision: int
    was_regenerated: bool
    is_cached: bool
    prompt_sha256: str
    metrics: ExtractionPromptMetrics
    custom_instructions_enabled: bool = False
    custom_instructions_revision: int | None = None
    custom_instructions_sha256: str | None = None


class ExtractionPromptStatus(BaseModel):
    is_generated: bool
    regeneration_required: bool
    generated_at: datetime | None = None
    cached_metadata_revision: int | None = None
    current_metadata_revision: int
    metadata_complete: bool
    prompt_sha256: str | None = None
    metrics: ExtractionPromptMetrics | None = None
    custom_instructions_enabled: bool = False
    custom_instructions_revision: int | None = None
    custom_instructions_sha256: str | None = None


class ExtractionPromptErrorResponse(BaseModel):
    error_code: str
    message: str
    missing_groups: list[dict]
    missing_fields: list[dict]
    missing_options: list[dict]
    placeholder_descriptions: list[dict]


class ExtractionFieldWarning(BaseModel):
    field_key: str | None = None
    code: str
    message: str


class ExtractionUsage(BaseModel):
    input_tokens: int | None = None
    cached_input_tokens: int | None = None
    output_tokens: int | None = None
    reasoning_tokens: int | None = None
    total_tokens: int | None = None


class RecordExtractionResult(BaseModel):
    status: str
    number_of_cases: int
    cases: list[dict[str, object | None]]
    warnings: list[ExtractionFieldWarning]
    metadata_revision: int
    prompt_sha256: str
    model: str
    reasoning_effort: str
    usage: ExtractionUsage | None = None
