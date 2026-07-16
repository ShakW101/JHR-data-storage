from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True)
class ExtractionCategoryOption:
    id: UUID
    option_value: str
    display_label: str
    description: str
    display_order: int


@dataclass(frozen=True)
class ExtractionField:
    id: UUID
    display_name: str
    field_key: str
    description: str
    storage_kind: str
    type_label: str
    display_order: int
    options: tuple[ExtractionCategoryOption, ...] = ()


@dataclass(frozen=True)
class ExtractionGroup:
    id: UUID
    display_name: str
    description: str
    display_order: int
    fields: tuple[ExtractionField, ...]


@dataclass(frozen=True)
class ExtractionMetadata:
    groups: tuple[ExtractionGroup, ...]

    @property
    def fields(self) -> tuple[ExtractionField, ...]:
        return tuple(field for group in self.groups for field in group.fields)

    @property
    def group_count(self) -> int:
        return len(self.groups)

    @property
    def field_count(self) -> int:
        return len(self.fields)

    @property
    def category_option_count(self) -> int:
        return sum(len(field.options) for field in self.fields)
