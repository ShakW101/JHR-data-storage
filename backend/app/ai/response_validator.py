from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.ai.config import MAX_AI_EXTRACTED_CASES
from app.ai.exceptions import AIExtractionError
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
    number_of_cases: int
    cases: list[dict[str, Any]]
    warnings: list[ExtractionValidationWarning]


class ExtractionResponseValidator:
    def validate(self, db: Session, raw: dict[str, Any], metadata: ExtractionMetadata) -> ValidatedExtraction:
        expected_keys = [field.field_key for field in metadata.fields]
        field_rows = self._load_fields(db, expected_keys)
        warnings: list[ExtractionValidationWarning] = []

        if set(raw) != {"number_of_cases", "cases"}:
            raise _invalid_response("OpenAI returned an unexpected response wrapper.")
        number_of_cases = raw["number_of_cases"]
        cases = raw["cases"]
        if not isinstance(number_of_cases, int) or isinstance(number_of_cases, bool) or number_of_cases < 0:
            raise _invalid_response("OpenAI returned an invalid case count.")
        if number_of_cases > MAX_AI_EXTRACTED_CASES:
            raise _invalid_response(
                "The AI identified more cases than this workflow can safely process. Please review the source or divide it into smaller files."
            )
        if not isinstance(cases, list):
            raise _invalid_response("OpenAI returned an invalid cases list.")
        if len(cases) != number_of_cases:
            raise _invalid_response("OpenAI returned a case count that does not match the cases list.")

        validated_cases: list[dict[str, Any]] = []
        for index, case in enumerate(cases):
            if not isinstance(case, dict):
                raise _invalid_response(f"OpenAI returned an invalid case item at position {index + 1}.")
            if set(case) != set(expected_keys):
                raise _invalid_response(f"OpenAI returned an invalid field set for case {index + 1}.")
            validated_cases.append(self._validate_case(case, expected_keys, field_rows, warnings, index))

        return ValidatedExtraction(number_of_cases=number_of_cases, cases=validated_cases, warnings=warnings)

    def _validate_case(
        self,
        raw: dict[str, Any],
        expected_keys: list[str],
        field_rows: dict[str, FieldDefinition],
        warnings: list[ExtractionValidationWarning],
        case_index: int,
    ) -> dict[str, Any]:
        values: dict[str, Any] = {}

        for key in expected_keys:
            field = field_rows.get(key)
            if field is None:
                raise _invalid_response(f"Field '{key}' is no longer active.")

            value = raw[key]
            if value is None:
                values[key] = None
                continue

            normalized = self._validate_value(field, value, warnings, case_index)
            values[key] = normalized

        return values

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
        case_index: int,
    ) -> Any:
        kind = field.field_type.storage_kind
        if kind == "text":
            return str(value).strip()
        if kind == "number":
            return self._validate_number(field, value, warnings, case_index)
        if kind == "date":
            return self._validate_date(field, value, warnings, case_index)
        if kind == "boolean":
            if isinstance(value, bool):
                return value
            raise _invalid_value(field, "The extracted value was not true or false.", case_index)
        if kind == "category":
            option_value = str(value).strip()
            for option in field.options:
                if option.option_value == option_value and option.is_active:
                    return option.option_value
            raise _invalid_value(
                field,
                f"The extracted category '{option_value}' is not active for this field.",
                case_index,
            )
        raise _invalid_value(field, "This field type cannot be extracted.", case_index)

    def _validate_number(
        self,
        field: FieldDefinition,
        value: Any,
        warnings: list[ExtractionValidationWarning],
        case_index: int,
    ) -> str | None:
        if not isinstance(value, str):
            raise _invalid_value(field, "The extracted number was not returned as a string.", case_index)
        try:
            parsed = parse_decimal(value)
        except NumberParseError:
            raise _invalid_value(field, "The extracted number was not a valid decimal.", case_index)
        if field.minimum_value is not None and parsed < Decimal(field.minimum_value):
            raise _invalid_value(field, f"Value must be at least {field.minimum_value}.", case_index)
        if field.maximum_value is not None and parsed > Decimal(field.maximum_value):
            raise _invalid_value(field, f"Value must be at most {field.maximum_value}.", case_index)
        if field.decimal_places is not None and _decimal_places(parsed) > field.decimal_places:
            raise _invalid_value(field, f"Use at most {field.decimal_places} decimal places.", case_index)
        return format_decimal(parsed)

    def _validate_date(
        self,
        field: FieldDefinition,
        value: Any,
        warnings: list[ExtractionValidationWarning],
        case_index: int,
    ) -> str | None:
        if not isinstance(value, str):
            raise _invalid_value(field, "The extracted date was not a string.", case_index)
        try:
            return date.fromisoformat(value.strip()).isoformat()
        except ValueError:
            raise _invalid_value(field, "The extracted date was not a valid calendar date.", case_index)


def _warning(field: FieldDefinition, code: str, message: str) -> ExtractionValidationWarning:
    return ExtractionValidationWarning(field_key=field.field_key, code=code, message=message)


def _invalid_response(message: str) -> AIExtractionError:
    return AIExtractionError("AI_EXTRACTION_RESPONSE_INVALID", message, status_code=502)


def _invalid_value(field: FieldDefinition, message: str, case_index: int) -> AIExtractionError:
    return _invalid_response(f"Case {case_index + 1}, field '{field.field_key}': {message}")


def _decimal_places(value: Decimal) -> int:
    exponent = value.as_tuple().exponent
    return abs(exponent) if exponent < 0 else 0
