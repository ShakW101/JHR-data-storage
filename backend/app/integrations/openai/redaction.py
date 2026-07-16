from __future__ import annotations

from collections.abc import Mapping
from typing import Any

SENSITIVE_KEYS = {"api_key", "authorization", "openai_api_key", "token", "secret"}
REDACTED = "[REDACTED]"


def redact_mapping(value: Mapping[str, Any]) -> dict[str, Any]:
    redacted: dict[str, Any] = {}
    for key, item in value.items():
        if any(sensitive in key.lower() for sensitive in SENSITIVE_KEYS):
            redacted[key] = REDACTED
        elif isinstance(item, Mapping):
            redacted[key] = redact_mapping(item)
        elif isinstance(item, list):
            redacted[key] = [redact_mapping(child) if isinstance(child, Mapping) else child for child in item]
        else:
            redacted[key] = item
    return redacted


def safe_error_message(message: str, *, api_key: str | None = None) -> str:
    sanitized = message
    if api_key:
        sanitized = sanitized.replace(api_key, REDACTED)
    for marker in ("Bearer ", "sk-"):
        if marker in sanitized:
            sanitized = sanitized.split(marker, 1)[0].rstrip() or "The OpenAI request failed."
    return sanitized[:500]
