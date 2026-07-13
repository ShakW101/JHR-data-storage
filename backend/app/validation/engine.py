from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session, selectinload

from app.models.metadata import FieldDefinition, FieldOption
from app.models.records import RecordValue
from app.schemas.common import ApiError


class ValidationFailure(Exception):
    def __init__(self, errors: list[ApiError]) -> None:
        self.errors = errors
        super().__init__("metadata validation failed")


@dataclass(frozen=True)
class NormalizedValue:
    field: FieldDefinition
    storage_kind: str
    value: Any
    option_ids: list[Any] | None = None
    is_clear: bool = False


def _error(field: FieldDefinition, code: str, message: str) -> ApiError:
    return ApiError(field_key=field.field_key, display_name=field.display_name, error_code=code, message=message)


def _is_blank(value: Any) -> bool:
    return value is None or (isinstance(value, str) and value.strip() == "")


def _decimal_places(value: Decimal) -> int:
    exponent = value.as_tuple().exponent
    return abs(exponent) if exponent < 0 else 0


class MetadataValidator:
    def __init__(self, db: Session) -> None:
        self.db = db

    def load_fields(self) -> dict[str, FieldDefinition]:
        stmt: Select[tuple[FieldDefinition]] = (
            select(FieldDefinition)
            .options(selectinload(FieldDefinition.field_type), selectinload(FieldDefinition.options))
            .order_by(FieldDefinition.display_order)
        )
        return {field.field_key: field for field in self.db.scalars(stmt).all()}

    def validate_payload(
        self,
        values_by_key: dict[str, Any],
        *,
        require_required_fields: bool,
        allow_inactive_fields: bool = False,
    ) -> list[NormalizedValue]:
        fields = self.load_fields()
        errors: list[ApiError] = []
        normalized: list[NormalizedValue] = []

        unknown = sorted(set(values_by_key) - set(fields))
        for field_key in unknown:
            errors.append(
                ApiError(
                    field_key=field_key,
                    display_name=None,
                    error_code="unknown_field",
                    message=f"Unknown field '{field_key}'.",
                )
            )

        for field in fields.values():
            if not field.is_active and not allow_inactive_fields:
                if field.field_key in values_by_key:
                    errors.append(_error(field, "inactive_field", "This field is inactive."))
                continue

            present = field.field_key in values_by_key
            value = values_by_key.get(field.field_key)
            if not present:
                if require_required_fields and field.is_required:
                    errors.append(_error(field, "required", "A value is required."))
                continue

            if _is_blank(value):
                if field.is_required or not field.allow_null:
                    errors.append(_error(field, "null_not_allowed", "This field cannot be blank."))
                else:
                    normalized.append(NormalizedValue(field, field.field_type.storage_kind, None, is_clear=True))
                continue

            item = self._normalize_one(field, value, errors)
            if item is not None:
                normalized.append(item)

        if errors:
            raise ValidationFailure(errors)
        return normalized

    def _normalize_one(
        self, field: FieldDefinition, value: Any, errors: list[ApiError]
    ) -> NormalizedValue | None:
        storage_kind = field.field_type.storage_kind
        if storage_kind == "text":
            return NormalizedValue(field, storage_kind, str(value).strip())
        if storage_kind == "integer":
            try:
                if isinstance(value, bool):
                    raise ValueError
                text = str(value).strip()
                if "." in text:
                    raise ValueError
                parsed = int(text)
            except (TypeError, ValueError):
                errors.append(_error(field, "invalid_integer", "Enter a whole number."))
                return None
            self._validate_min_max(field, Decimal(parsed), errors)
            return NormalizedValue(field, storage_kind, parsed)
        if storage_kind == "decimal":
            try:
                parsed = Decimal(str(value).strip())
            except (InvalidOperation, ValueError):
                errors.append(_error(field, "invalid_decimal", "Enter a valid number."))
                return None
            self._validate_min_max(field, parsed, errors)
            if field.decimal_places is not None and _decimal_places(parsed) > field.decimal_places:
                errors.append(
                    _error(field, "decimal_places", f"Use at most {field.decimal_places} decimal places.")
                )
            return NormalizedValue(field, storage_kind, parsed)
        if storage_kind == "boolean":
            if isinstance(value, bool):
                return NormalizedValue(field, storage_kind, value)
            lowered = str(value).strip().lower()
            if lowered in {"true", "1", "yes"}:
                return NormalizedValue(field, storage_kind, True)
            if lowered in {"false", "0", "no"}:
                return NormalizedValue(field, storage_kind, False)
            errors.append(_error(field, "invalid_boolean", "Choose true or false."))
            return None
        if storage_kind == "date":
            try:
                parsed = date.fromisoformat(str(value).strip())
            except ValueError:
                errors.append(_error(field, "invalid_date", "Enter a date in YYYY-MM-DD format."))
                return None
            return NormalizedValue(field, storage_kind, parsed)
        if storage_kind == "single_option":
            option = self._find_option(field, str(value).strip(), errors, require_active=True)
            if option is None:
                return None
            return NormalizedValue(field, storage_kind, option.option_value, option_ids=[option.id])
        if storage_kind == "multiple_options":
            if not isinstance(value, list):
                errors.append(_error(field, "invalid_multiple_options", "Choose one or more configured options."))
                return None
            option_ids = []
            seen: set[str] = set()
            for raw in value:
                option_value = str(raw).strip()
                if option_value in seen:
                    errors.append(_error(field, "duplicate_option", f"Option '{option_value}' was selected twice."))
                    continue
                seen.add(option_value)
                option = self._find_option(field, option_value, errors, require_active=True)
                if option is not None:
                    option_ids.append(option.id)
            return NormalizedValue(field, storage_kind, list(seen), option_ids=option_ids)
        errors.append(_error(field, "unsupported_type", f"Unsupported storage kind '{storage_kind}'."))
        return None

    def _validate_min_max(self, field: FieldDefinition, value: Decimal, errors: list[ApiError]) -> None:
        if field.minimum_value is not None and value < Decimal(field.minimum_value):
            errors.append(_error(field, "minimum_value", f"Value must be at least {field.minimum_value}."))
        if field.maximum_value is not None and value > Decimal(field.maximum_value):
            errors.append(_error(field, "maximum_value", f"Value must be at most {field.maximum_value}."))

    def _find_option(
        self, field: FieldDefinition, option_value: str, errors: list[ApiError], *, require_active: bool
    ) -> FieldOption | None:
        for option in field.options:
            if option.option_value == option_value:
                if require_active and not option.is_active:
                    errors.append(_error(field, "inactive_option", f"Option '{option.display_label}' is inactive."))
                    return None
                return option
        errors.append(_error(field, "invalid_option", f"'{option_value}' is not a configured option."))
        return None


def field_has_values(db: Session, field: FieldDefinition) -> bool:
    count = db.scalar(select(func.count()).select_from(RecordValue).where(RecordValue.field_definition_id == field.id))
    return bool(count)
