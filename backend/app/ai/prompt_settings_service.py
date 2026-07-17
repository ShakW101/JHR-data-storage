from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
import hashlib

from sqlalchemy.orm import Session

from app.ai.metadata_revision import invalidate_prompt_cache_after_commit, mark_extraction_metadata_changed
from app.models.settings import AIPromptSettings
from app.services.metadata_service import write_metadata_log

AI_CUSTOM_INSTRUCTIONS_MAX_LENGTH = 10_000
AI_PROMPT_SETTINGS_ID = 1


class CustomInstructionsError(ValueError):
    def __init__(self, code: str, message: str) -> None:
        self.code = code
        super().__init__(message)


@dataclass(frozen=True)
class CustomExtractionInstructions:
    text: str | None
    enabled: bool
    updated_at: datetime | None
    revision: int
    sha256: str | None
    max_length: int = AI_CUSTOM_INSTRUCTIONS_MAX_LENGTH
    prompt_regeneration_required: bool = False


class AIPromptSettingsService:
    def get_custom_instructions(self, db: Session) -> CustomExtractionInstructions:
        settings = self._get_or_create(db)
        return self._to_dataclass(settings)

    def save_custom_instructions(self, db: Session, text: str) -> CustomExtractionInstructions:
        normalized = normalize_custom_instructions(text)
        settings = self._get_or_create(db)
        if normalized == (settings.custom_instructions or None):
            return self._to_dataclass(settings, prompt_regeneration_required=False)

        old_enabled = settings.custom_instructions_enabled
        old_sha = settings.custom_instructions_sha256
        settings.custom_instructions = normalized
        settings.custom_instructions_enabled = bool(normalized)
        settings.custom_instructions_sha256 = checksum(normalized)
        settings.custom_instructions_revision += 1
        revision = mark_extraction_metadata_changed(db, trigger="custom_instructions_changed")
        write_metadata_log(
            db,
            entity_type="ai_prompt_settings",
            entity_id=None,
            entity_key="custom_instructions",
            action=_action_for_change(old_enabled, settings.custom_instructions_enabled),
            old_value={"enabled": old_enabled, "sha256": old_sha},
            new_value={
                "enabled": settings.custom_instructions_enabled,
                "character_count": len(normalized or ""),
                "sha256": settings.custom_instructions_sha256,
                "custom_instructions_revision": settings.custom_instructions_revision,
                "prompt_revision": revision,
            },
            change_source="settings",
        )
        db.commit()
        invalidate_prompt_cache_after_commit()
        return self._to_dataclass(settings, prompt_regeneration_required=True)

    def clear_custom_instructions(self, db: Session) -> CustomExtractionInstructions:
        return self.save_custom_instructions(db, "")

    def _get_or_create(self, db: Session) -> AIPromptSettings:
        settings = db.get(AIPromptSettings, AI_PROMPT_SETTINGS_ID)
        if settings is None:
            settings = AIPromptSettings(
                id=AI_PROMPT_SETTINGS_ID,
                custom_instructions=None,
                custom_instructions_enabled=False,
                custom_instructions_revision=1,
            )
            db.add(settings)
            db.flush()
        return settings

    def _to_dataclass(
        self,
        settings: AIPromptSettings,
        *,
        prompt_regeneration_required: bool = False,
    ) -> CustomExtractionInstructions:
        return CustomExtractionInstructions(
            text=settings.custom_instructions if settings.custom_instructions_enabled else None,
            enabled=settings.custom_instructions_enabled,
            updated_at=settings.updated_at,
            revision=settings.custom_instructions_revision,
            sha256=settings.custom_instructions_sha256 if settings.custom_instructions_enabled else None,
            prompt_regeneration_required=prompt_regeneration_required,
        )


def normalize_custom_instructions(text: str) -> str | None:
    if not isinstance(text, str):
        raise CustomInstructionsError("CUSTOM_INSTRUCTIONS_INVALID_TEXT", "Custom instructions must be text.")
    if "\x00" in text:
        raise CustomInstructionsError("CUSTOM_INSTRUCTIONS_INVALID_TEXT", "Custom instructions contain invalid text.")
    normalized = text.replace("\r\n", "\n").replace("\r", "\n").strip()
    if not normalized:
        return None
    if len(normalized) > AI_CUSTOM_INSTRUCTIONS_MAX_LENGTH:
        raise CustomInstructionsError(
            "CUSTOM_INSTRUCTIONS_TOO_LONG",
            f"Custom instructions cannot exceed {AI_CUSTOM_INSTRUCTIONS_MAX_LENGTH:,} characters.",
        )
    return normalized


def checksum(text: str | None) -> str | None:
    if not text:
        return None
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _action_for_change(was_enabled: bool, is_enabled: bool) -> str:
    if not is_enabled:
        return "custom_instructions_cleared"
    if was_enabled:
        return "custom_instructions_updated"
    return "custom_instructions_configured"


ai_prompt_settings_service = AIPromptSettingsService()
