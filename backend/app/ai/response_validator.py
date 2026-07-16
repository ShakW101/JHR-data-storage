from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.ai.extraction_metadata import ExtractionMetadata
from app.models.metadata import FieldDefinition
from app.utils.numbers import NumberParseError, format_decimal, parse_decimal


@dataclass(frozen=True)
class ExtractionValidationWarning:
    field_key: str | None
    code: str
    message: str


@dataclass(frozen=True)
class ValidatedExtraction:
    values: dict[str, Any]
    warnings: list[ExtractionValidationWarning]


class ExtractionResponseValidator:
    def validate(self, db: Session, raw: dict[str, Any], metadata: ExtractionMetadata) -> ValidatedExtraction:
        expected_keys = [field.field_key for field in metadata.fields]
        field_rows = self._load_fields(db, expected_keys)
        values: dict[str, Any] = {}
        warnings: list[ExtractionValidationWarning] = []

        for key in sorted(set(raw) - set(expected_keys)):
            warnings.append(
                ExtractionValidationWarning(
                    field_key=key,
                    code="UNKNOWN_FIELD",
                    message=f"OpenAI returned unknown field '{key}', so it was ignored.",
                )
            )

        for key in expected_keys:
            field = field_rows.get(key)
            if field is None:
                values[key] = None
                warnings.append(
                    ExtractionValidationWarning(
                        field_key=key,
                        code="FIELD_NOT_ACTIVE",
                        message=f"Field '{key}' is no longer active.",
                    )
                )
                continue
            if key not in raw:
                values[key] = None
                warnings.append(
                    ExtractionValidationWarning(
                        field_key=key,
                        code="MISSING_FIELD",
                        message=f"OpenAI did not return field '{key}'.",
                    )
                )
                continue

            value = raw[key]
            if value is None:
                values[key] = None
                continue

            normalized = self._validate_value(field, value, warnings)
            values[key] = normalized

        return ValidatedExtraction(values=values, warnings=warnings)

    def _load_fields(self, db: Session, field_keys: list[str]) -> dict[str, FieldDefinition]:
        rows = db.scalars(
            select(FieldDefinition)
            .where(FieldDefinition.field_key.in_(field_keys), FieldDefinition.is_active.is_(True))
            .options(selectinload(FieldDefinition.field_type), selectinload(FieldDefinition.options))
        ).all()
        return {field.field_key: field for field in rows}

    def _validate_value(
        self,
        field: FieldDefinition,
        value: Any,
        warnings: list[ExtractionValidationWarning],
    ) -> Any:
        kind = field.field_type.storage_kind
        if kind == "text":
            return str(value).strip()
        if kind == "number":
            return self._validate_number(field, value, warnings)
        if kind == "date":
            return self._validate_date(field, value, warnings)
        if kind == "boolean":
            if isinstance(value, bool):
                return value
            warnings.append(_warning(field, "INVALID_BOOLEAN", "The extracted value was not true or false."))
            return None
        if kind == "category":
            option_value = str(value).strip()
            for option in field.options:
                if option.option_value == option_value and option.is_active:
                    return option.option_value
            warnings.append(
                _warning(
                    field,
                    "INVALID_CATEGORY",
                    f"The extracted category '{option_value}' is not active for this field.",
                )
            )
            return None
        warnings.append(_warning(field, "UNSUPPORTED_FIELD_TYPE", "This field type cannot be extracted."))
        return None

    def _validate_number(
        self,
        field: FieldDefinition,
        value: Any,
        warnings: list[ExtractionValidationWarning],
    ) -> str | None:
        if not isinstance(value, str):
            warnings.append(_warning(field, "INVALID_NUMBER", "The extracted number was not returned as a string."))
            return None
        try:
            parsed = parse_decimal(value)
        except NumberParseError:
            warnings.append(_warning(field, "INVALID_NUMBER", "The extracted number was not a valid decimal."))
            return None
        if field.minimum_value is not None and parsed < Decimal(field.minimum_value):
            warnings.append(_warning(field, "MINIMUM_VALUE", f"Value must be at least {field.minimum_value}."))
            return None
        if field.maximum_value is not None and parsed > Decimal(field.maximum_value):
            warnings.append(_warning(field, "MAXIMUM_VALUE", f"Value must be at most {field.maximum_value}."))
            return None
        if field.decimal_places is not None and _decimal_places(parsed) > field.decimal_places:
            warnings.append(
                _warning(field, "DECIMAL_PLACES", f"Use at most {field.decimal_places} decimal places.")
            )
            return None
        return format_decimal(parsed)

    def _validate_date(
        self,
        field: FieldDefinition,
        value: Any,
        warnings: list[ExtractionValidationWarning],
    ) -> str | None:
        if not isinstance(value, str):
            warnings.append(_warning(field, "INVALID_DATE", "The extracted date was not a string."))
            return None
        try:
            return date.fromisoformat(value.strip()).isoformat()
        except ValueError:
            warnings.append(_warning(field, "INVALID_DATE", "The extracted date was not a valid calendar date."))
            return None


def _warning(field: FieldDefinition, code: str, message: str) -> ExtractionValidationWarning:
    return ExtractionValidationWarning(field_key=field.field_key, code=code, message=message)


def _decimal_places(value: Decimal) -> int:
    exponent = value.as_tuple().exponent
    return abs(exponent) if exponent < 0 else 0
