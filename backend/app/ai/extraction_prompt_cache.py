from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from threading import RLock

from app.ai.schemas import ExtractionPromptMetrics


@dataclass
class ExtractionPromptCacheState:
    prompt: str | None = None
    is_generated: bool = False
    regeneration_required: bool = True
    metadata_revision: int | None = None
    generated_at: datetime | None = None
    prompt_sha256: str | None = None
    metrics: ExtractionPromptMetrics | None = None
    custom_instructions_enabled: bool = False
    custom_instructions_revision: int | None = None
    custom_instructions_sha256: str | None = None
    prompt_format_version: int | None = None


class ExtractionPromptCache:
    def __init__(self) -> None:
        self._state = ExtractionPromptCacheState()
        self._lock = RLock()

    @property
    def lock(self) -> RLock:
        return self._lock

    def state(self) -> ExtractionPromptCacheState:
        with self._lock:
            return ExtractionPromptCacheState(**self._state.__dict__)

    def is_valid_for_revision(self, revision: int, *, prompt_format_version: int) -> bool:
        with self._lock:
            return (
                self._state.is_generated
                and not self._state.regeneration_required
                and self._state.metadata_revision == revision
                and self._state.prompt_format_version == prompt_format_version
                and self._state.prompt is not None
            )

    def save(
        self,
        *,
        prompt: str,
        metadata_revision: int,
        generated_at: datetime,
        prompt_sha256: str,
        metrics: ExtractionPromptMetrics,
        custom_instructions_enabled: bool,
        custom_instructions_revision: int | None,
        custom_instructions_sha256: str | None,
        prompt_format_version: int,
    ) -> None:
        with self._lock:
            self._state = ExtractionPromptCacheState(
                prompt=prompt,
                is_generated=True,
                regeneration_required=False,
                metadata_revision=metadata_revision,
                generated_at=generated_at,
                prompt_sha256=prompt_sha256,
                metrics=metrics,
                custom_instructions_enabled=custom_instructions_enabled,
                custom_instructions_revision=custom_instructions_revision,
                custom_instructions_sha256=custom_instructions_sha256,
                prompt_format_version=prompt_format_version,
            )

    def invalidate(self) -> None:
        with self._lock:
            self._state.regeneration_required = True


extraction_prompt_cache = ExtractionPromptCache()
