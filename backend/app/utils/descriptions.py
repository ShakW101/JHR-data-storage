from __future__ import annotations

MAX_DESCRIPTION_LENGTH = 2000
PLACEHOLDER_PREFIX = "TODO:"


class DescriptionValidationError(ValueError):
    pass


def validate_description(value: str | None, *, entity_label: str = "description") -> str:
    if not isinstance(value, str):
        raise DescriptionValidationError(f"A description is required for this {entity_label}.")
    trimmed = value.strip()
    if not trimmed:
        raise DescriptionValidationError(f"A description is required for this {entity_label}.")
    if len(trimmed) > MAX_DESCRIPTION_LENGTH:
        raise DescriptionValidationError(
            f"Description must be {MAX_DESCRIPTION_LENGTH} characters or fewer."
        )
    return trimmed


def is_placeholder_description(value: str | None) -> bool:
    return bool(value and value.strip().casefold().startswith(PLACEHOLDER_PREFIX.casefold()))
