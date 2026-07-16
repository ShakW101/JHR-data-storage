from decimal import Decimal
from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field, field_validator, model_validator

from app.schemas.common import OrmModel
from app.utils.descriptions import MAX_DESCRIPTION_LENGTH, validate_description


class FieldTypeRead(OrmModel):
    id: UUID
    type_key: str
    display_name: str
    storage_kind: str
    supports_options: bool
    supports_min_max: bool
    supports_decimal_places: bool
    supports_multiple_values: bool
    is_active: bool


class FieldGroupRead(OrmModel):
    id: UUID
    group_key: str
    display_name: str
    description: str
    display_order: int
    is_active: bool
    field_count: int = 0


class FieldGroupCreate(BaseModel):
    group_key: str = Field(pattern=r"^[a-z0-9_]+$")
    display_name: str
    description: str = Field(max_length=MAX_DESCRIPTION_LENGTH)
    display_order: int = 0
    is_active: bool = True

    @field_validator("group_key", "display_name")
    @classmethod
    def trim_required_text(cls, value: str) -> str:
        trimmed = value.strip()
        if not trimmed:
            raise ValueError("Value cannot be blank.")
        return trimmed

    @field_validator("description")
    @classmethod
    def trim_description(cls, value: str) -> str:
        return validate_description(value, entity_label="field group")


class FieldGroupUpdate(BaseModel):
    display_name: str | None = None
    description: str | None = Field(default=None, max_length=MAX_DESCRIPTION_LENGTH)
    display_order: int | None = None
    is_active: bool | None = None

    @field_validator("display_name")
    @classmethod
    def trim_display_name(cls, value: str | None) -> str | None:
        if value is None:
            return value
        trimmed = value.strip()
        if not trimmed:
            raise ValueError("Display name cannot be blank.")
        return trimmed

    @field_validator("description")
    @classmethod
    def trim_description(cls, value: str | None) -> str | None:
        if value is None:
            return value
        return validate_description(value, entity_label="field group")


class FieldGroupOrderItem(BaseModel):
    id: UUID
    display_order: int


class FieldGroupReorder(BaseModel):
    groups: list[FieldGroupOrderItem]


class FieldGroupUsageRead(BaseModel):
    group_id: UUID
    field_count: int


class FieldOptionRead(OrmModel):
    id: UUID
    field_definition_id: UUID
    option_value: str
    display_label: str
    description: str
    display_order: int
    is_active: bool
    usage_count: int = 0


class FieldOptionCreate(BaseModel):
    option_value: str
    display_label: str
    description: str = Field(max_length=MAX_DESCRIPTION_LENGTH)
    display_order: int | None = None
    is_active: bool = True

    @field_validator("option_value", "display_label")
    @classmethod
    def trim_nonblank(cls, value: str) -> str:
        trimmed = value.strip()
        if not trimmed:
            raise ValueError("Value cannot be blank.")
        return trimmed

    @field_validator("description")
    @classmethod
    def trim_description(cls, value: str) -> str:
        return validate_description(value, entity_label="category option")


class FieldOptionUpdate(BaseModel):
    display_label: str | None = None
    description: str | None = Field(default=None, max_length=MAX_DESCRIPTION_LENGTH)
    display_order: int | None = None
    is_active: bool | None = None

    @field_validator("display_label")
    @classmethod
    def trim_label(cls, value: str | None) -> str | None:
        if value is None:
            return value
        trimmed = value.strip()
        if not trimmed:
            raise ValueError("Display label cannot be blank.")
        return trimmed

    @field_validator("description")
    @classmethod
    def trim_description(cls, value: str | None) -> str | None:
        if value is None:
            return value
        return validate_description(value, entity_label="category option")


class FieldDefinitionRead(OrmModel):
    id: UUID
    field_key: str
    display_name: str
    description: str
    source_column_name: str | None = None
    field_type_id: UUID
    field_group_id: UUID | None = None
    is_required: bool
    allow_null: bool
    is_active: bool
    display_order: int
    default_value: str | None = None
    minimum_value: Decimal | None = None
    maximum_value: Decimal | None = None
    decimal_places: int | None = None
    unit: str | None = None
    placeholder: str | None = None
    help_text: str | None = None
    is_unique: bool
    show_in_table: bool
    is_searchable: bool
    is_filterable: bool
    field_type: FieldTypeRead
    field_group: FieldGroupRead | None = None
    options: list[FieldOptionRead] = []
    usage_count: int = 0


class FieldDefinitionCreate(BaseModel):
    field_key: str = Field(pattern=r"^[a-z][a-z0-9_]*$")
    display_name: str
    description: str = Field(max_length=MAX_DESCRIPTION_LENGTH)
    source_column_name: str | None = None
    field_type_id: UUID
    field_group_id: UUID | None = None
    is_required: bool = False
    allow_null: bool = True
    is_active: bool = True
    display_order: int = 0
    default_value: str | None = None
    minimum_value: Decimal | None = None
    maximum_value: Decimal | None = None
    decimal_places: int | None = None
    unit: str | None = None
    placeholder: str | None = None
    help_text: str | None = None
    is_unique: bool = False
    show_in_table: bool = False
    is_searchable: bool = False
    is_filterable: bool = False

    @field_validator("field_key", "display_name")
    @classmethod
    def trim_required_text(cls, value: str) -> str:
        trimmed = value.strip()
        if not trimmed:
            raise ValueError("Value cannot be blank.")
        return trimmed

    @field_validator("description")
    @classmethod
    def trim_description(cls, value: str) -> str:
        return validate_description(value, entity_label="field")


class FieldDefinitionUpdate(BaseModel):
    display_name: str | None = None
    description: str | None = Field(default=None, max_length=MAX_DESCRIPTION_LENGTH)
    field_type_id: UUID | None = None
    field_group_id: UUID | None = None
    is_required: bool | None = None
    allow_null: bool | None = None
    is_active: bool | None = None
    display_order: int | None = None
    default_value: str | None = None
    minimum_value: Decimal | None = None
    maximum_value: Decimal | None = None
    decimal_places: int | None = None
    unit: str | None = None
    placeholder: str | None = None
    help_text: str | None = None
    is_unique: bool | None = None
    show_in_table: bool | None = None
    is_searchable: bool | None = None
    is_filterable: bool | None = None

    @field_validator("display_name")
    @classmethod
    def trim_display_name(cls, value: str | None) -> str | None:
        if value is None:
            return value
        trimmed = value.strip()
        if not trimmed:
            raise ValueError("Display name cannot be blank.")
        return trimmed

    @field_validator("description")
    @classmethod
    def trim_description(cls, value: str | None) -> str | None:
        if value is None:
            return value
        return validate_description(value, entity_label="field")


class FieldDefinitionCreateWithOptions(BaseModel):
    field: FieldDefinitionCreate
    options: list[FieldOptionCreate] = []

    @model_validator(mode="after")
    def validate_option_uniqueness(self) -> "FieldDefinitionCreateWithOptions":
        values = [option.option_value for option in self.options]
        labels = [option.display_label.casefold() for option in self.options]
        if len(values) != len(set(values)):
            raise ValueError("Option values must be unique within the field.")
        if len(labels) != len(set(labels)):
            raise ValueError("Option display labels must be unique within the field.")
        return self


class DeleteConfirmation(BaseModel):
    confirmation_text: str


class FieldUsageRead(BaseModel):
    field_id: UUID
    record_count: int
    option_count: int


class OptionUsageRead(BaseModel):
    option_id: UUID
    record_count: int


class MetadataAuditRead(OrmModel):
    id: UUID
    entity_type: str
    entity_id: UUID | None
    entity_key: str | None
    action: str
    old_value_json: dict[str, Any] | None
    new_value_json: dict[str, Any] | None
    changed_at: datetime
    changed_by: str | None
    change_source: str


class MissingGroupDescriptionRead(BaseModel):
    id: UUID
    group_key: str
    display_name: str


class MissingFieldDescriptionRead(BaseModel):
    id: UUID
    field_key: str
    display_name: str


class MissingOptionDescriptionRead(BaseModel):
    id: UUID
    field_key: str
    option_value: str
    display_label: str


class PlaceholderDescriptionRead(BaseModel):
    entity_type: str
    id: UUID
    entity_key: str
    display_name: str
    description: str


class DescriptionStatusRead(BaseModel):
    is_complete: bool
    missing_group_descriptions: list[MissingGroupDescriptionRead]
    missing_field_descriptions: list[MissingFieldDescriptionRead]
    missing_option_descriptions: list[MissingOptionDescriptionRead]
    placeholder_descriptions: list[PlaceholderDescriptionRead]
