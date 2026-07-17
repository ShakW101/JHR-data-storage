from __future__ import annotations

from typing import Any

from app.ai.config import MAX_AI_EXTRACTED_CASES
from app.ai.extraction_metadata import ExtractionField, ExtractionMetadata


class ExtractionSchemaBuilder:
    def build(self, metadata: ExtractionMetadata) -> dict[str, Any]:
        properties: dict[str, Any] = {}
        required: list[str] = []
        for field in metadata.fields:
            properties[field.field_key] = self._field_schema(field)
            required.append(field.field_key)

        case_schema = {
            "type": "object",
            "properties": properties,
            "required": required,
            "additionalProperties": False,
        }
        return {
            "type": "object",
            "properties": {
                "number_of_cases": {
                    "type": "integer",
                    "minimum": 0,
                    "maximum": MAX_AI_EXTRACTED_CASES,
                },
                "cases": {
                    "type": "array",
                    "maxItems": MAX_AI_EXTRACTED_CASES,
                    "items": case_schema,
                },
            },
            "required": ["number_of_cases", "cases"],
            "additionalProperties": False,
        }

    def _field_schema(self, field: ExtractionField) -> dict[str, Any]:
        description = field.description
        if field.storage_kind == "number":
            description = f"Return the numeric value as a decimal string. {description}"
            value_schema: dict[str, Any] = {
                "type": "string",
                "pattern": r"^-?\d+(?:\.\d+)?$",
            }
        elif field.storage_kind == "date":
            value_schema = {
                "type": "string",
                "pattern": r"^\d{4}-\d{2}-\d{2}$",
            }
        elif field.storage_kind == "boolean":
            value_schema = {"type": "boolean"}
        elif field.storage_kind == "category":
            value_schema = {
                "type": "string",
                "enum": [option.option_value for option in field.options],
            }
        else:
            value_schema = {"type": "string"}

        return {
            "anyOf": [
                value_schema,
                {"type": "null"},
            ],
            "description": description,
        }
