from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field

from app.schemas.common import OrmModel


class FieldValueInput(BaseModel):
    field_key: str
    value: Any = None


class RecordCreate(BaseModel):
    record_identifier: str | None = None
    values: list[FieldValueInput] = Field(default_factory=list)
    ai_assisted: bool = False
    ai_prompt_sha256: str | None = None
    ai_metadata_revision: int | None = None
    ai_model: str | None = None


class RecordUpdate(BaseModel):
    values: list[FieldValueInput] = Field(default_factory=list)
    version: int | None = None


class PdfStatusRead(BaseModel):
    status: str
    managed_filename: str | None = None
    original_filename: str | None = None
    stored_at: datetime | None = None
    file_size_bytes: int | None = None
    checksum_sha256: str | None = None
    exists: bool = False
    can_open_in_system_reader: bool = True


class RecordListItem(BaseModel):
    id: UUID
    record_identifier: str
    pdf_status: PdfStatusRead
    is_deleted: bool
    created_at: datetime
    updated_at: datetime
    values: dict[str, Any]


class RecordListResponse(BaseModel):
    items: list[RecordListItem]
    total: int
    page: int
    page_size: int


class RecordDetail(RecordListItem):
    deleted_at: datetime | None
    version: int


class AuditLogRead(OrmModel):
    id: UUID
    record_id: UUID
    field_definition_id: UUID | None
    action: str
    old_value_json: dict | None
    new_value_json: dict | None
    changed_at: datetime
    changed_by: str | None
    change_source: str
