from __future__ import annotations

from datetime import UTC, datetime
import hashlib

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.ai.exceptions import ExtractionPromptMetadataIncomplete
from app.ai.extraction_metadata import (
    ExtractionCategoryOption,
    ExtractionField,
    ExtractionGroup,
    ExtractionMetadata,
)
from app.ai.extraction_prompt_builder import CANONICAL_PROMPT_FORMAT_VERSION, ExtractionPromptBuilder
from app.ai.extraction_prompt_cache import ExtractionPromptCache, extraction_prompt_cache
from app.ai.metadata_revision import get_metadata_revision
from app.ai.prompt_settings_service import AIPromptSettingsService, ai_prompt_settings_service
from app.ai.schemas import ExtractionPromptMetrics, GeneratedExtractionPrompt
from app.models.audit import MetadataChangeLog
from app.models.metadata import FieldDefinition, FieldGroup
from app.services import metadata_service

TYPE_LABELS = {
    "text": "Text",
    "number": "Number",
    "date": "Date",
    "category": "Category",
    "boolean": "True/False",
}


class ExtractionMetadataService:
    def load_active_metadata(self, db: Session) -> ExtractionMetadata:
        status = metadata_service.description_status(db)
        if not status["is_complete"]:
            self._audit_blocked_generation(db, status)
            raise ExtractionPromptMetadataIncomplete(status)

        groups = list(
            db.scalars(
                select(FieldGroup)
                .where(FieldGroup.is_active.is_(True))
                .options(
                    selectinload(FieldGroup.fields)
                    .selectinload(FieldDefinition.field_type),
                    selectinload(FieldGroup.fields)
                    .selectinload(FieldDefinition.options),
                )
                .order_by(FieldGroup.display_order, FieldGroup.display_name, FieldGroup.id)
            ).unique()
        )
        extraction_groups: list[ExtractionGroup] = []
        for group in groups:
            fields = [
                field for field in group.fields
                if field.is_active and field.field_type and field.field_type.is_active
            ]
            fields.sort(key=lambda item: (item.display_order, item.display_name, str(item.id)))
            extraction_fields: list[ExtractionField] = []
            for field in fields:
                options = tuple(
                    ExtractionCategoryOption(
                        id=option.id,
                        option_value=option.option_value,
                        display_label=option.display_label,
                        description=option.description,
                        display_order=option.display_order,
                    )
                    for option in sorted(
                        [option for option in field.options if option.is_active],
                        key=lambda item: (item.display_order, item.display_label, str(item.id)),
                    )
                )
                extraction_fields.append(
                    ExtractionField(
                        id=field.id,
                        display_name=field.display_name,
                        field_key=field.field_key,
                        description=field.description,
                        storage_kind=field.field_type.storage_kind,
                        type_label=TYPE_LABELS[field.field_type.storage_kind],
                        display_order=field.display_order,
                        options=options,
                    )
                )
            if extraction_fields:
                extraction_groups.append(
                    ExtractionGroup(
                        id=group.id,
                        display_name=group.display_name,
                        description=group.description,
                        display_order=group.display_order,
                        fields=tuple(extraction_fields),
                    )
                )
        return ExtractionMetadata(groups=tuple(extraction_groups))

    def _audit_blocked_generation(self, db: Session, status: dict) -> None:
        db.add(
            MetadataChangeLog(
                entity_type="ai_extraction_prompt",
                entity_id=None,
                entity_key="extraction_prompt",
                action="prompt_generation_blocked_metadata_incomplete",
                new_value_json={
                    "missing_groups": len(status["missing_group_descriptions"]),
                    "missing_fields": len(status["missing_field_descriptions"]),
                    "missing_options": len(status["missing_option_descriptions"]),
                    "placeholder_descriptions": len(status["placeholder_descriptions"]),
                },
                change_source="ai_prompt",
            )
        )
        db.commit()


class ExtractionPromptService:
    def __init__(
        self,
        *,
        cache: ExtractionPromptCache | None = None,
        metadata_loader: ExtractionMetadataService | None = None,
        builder: ExtractionPromptBuilder | None = None,
        prompt_settings: AIPromptSettingsService | None = None,
    ) -> None:
        self.cache = cache or extraction_prompt_cache
        self.metadata_loader = metadata_loader or ExtractionMetadataService()
        self.builder = builder or ExtractionPromptBuilder()
        self.prompt_settings = prompt_settings or ai_prompt_settings_service

    def get_prompt(self, db: Session) -> GeneratedExtractionPrompt:
        revision = get_metadata_revision(db)
        with self.cache.lock:
            if self.cache.is_valid_for_revision(revision, prompt_format_version=CANONICAL_PROMPT_FORMAT_VERSION):
                return self._from_cache(was_regenerated=False, is_cached=True)
            return self._generate_locked(db, revision, force=False)

    def force_regenerate(self, db: Session) -> GeneratedExtractionPrompt:
        revision = get_metadata_revision(db)
        with self.cache.lock:
            return self._generate_locked(db, revision, force=True)

    def status(self, db: Session) -> dict:
        revision = get_metadata_revision(db)
        state = self.cache.state()
        complete = metadata_service.description_status(db)["is_complete"]
        regeneration_required = (
            state.regeneration_required
            or state.metadata_revision != revision
            or state.prompt_format_version != CANONICAL_PROMPT_FORMAT_VERSION
        )
        return {
            "is_generated": state.is_generated,
            "regeneration_required": regeneration_required,
            "generated_at": state.generated_at,
            "cached_metadata_revision": state.metadata_revision,
            "current_metadata_revision": revision,
            "metadata_complete": complete,
            "prompt_sha256": state.prompt_sha256,
            "metrics": state.metrics,
            "custom_instructions_enabled": state.custom_instructions_enabled,
            "custom_instructions_revision": state.custom_instructions_revision,
            "custom_instructions_sha256": state.custom_instructions_sha256,
        }

    def invalidate(self) -> None:
        self.cache.invalidate()

    def _generate_locked(
        self, db: Session, revision: int, *, force: bool
    ) -> GeneratedExtractionPrompt:
        previous = self.cache.state()
        metadata = self.metadata_loader.load_active_metadata(db)
        custom_instructions = self.prompt_settings.get_custom_instructions(db)
        prompt = self.builder.build(metadata, custom_instructions)
        generated_at = datetime.now(UTC)
        checksum = hashlib.sha256(prompt.encode("utf-8")).hexdigest()
        metrics = ExtractionPromptMetrics(
            character_count=len(prompt),
            byte_count=len(prompt.encode("utf-8")),
            group_count=metadata.group_count,
            field_count=metadata.field_count,
            category_option_count=metadata.category_option_count,
        )
        self.cache.save(
            prompt=prompt,
            metadata_revision=revision,
            generated_at=generated_at,
            prompt_sha256=checksum,
            metrics=metrics,
            custom_instructions_enabled=custom_instructions.enabled,
            custom_instructions_revision=custom_instructions.revision,
            custom_instructions_sha256=custom_instructions.sha256,
            prompt_format_version=CANONICAL_PROMPT_FORMAT_VERSION,
        )
        self._audit_generated(
            db,
            revision,
            checksum,
            metrics,
            force=force,
            custom_instructions_enabled=custom_instructions.enabled,
            custom_instructions_revision=custom_instructions.revision,
            custom_instructions_sha256=custom_instructions.sha256,
        )
        return GeneratedExtractionPrompt(
            prompt=prompt,
            generated_at=generated_at,
            metadata_revision=revision,
            was_regenerated=previous.is_generated or force,
            is_cached=False,
            prompt_sha256=checksum,
            metrics=metrics,
            custom_instructions_enabled=custom_instructions.enabled,
            custom_instructions_revision=custom_instructions.revision,
            custom_instructions_sha256=custom_instructions.sha256,
        )

    def _from_cache(self, *, was_regenerated: bool, is_cached: bool) -> GeneratedExtractionPrompt:
        state = self.cache.state()
        assert state.prompt is not None
        assert state.generated_at is not None
        assert state.metadata_revision is not None
        assert state.prompt_sha256 is not None
        assert state.metrics is not None
        return GeneratedExtractionPrompt(
            prompt=state.prompt,
            generated_at=state.generated_at,
            metadata_revision=state.metadata_revision,
            was_regenerated=was_regenerated,
            is_cached=is_cached,
            prompt_sha256=state.prompt_sha256,
            metrics=state.metrics,
            custom_instructions_enabled=state.custom_instructions_enabled,
            custom_instructions_revision=state.custom_instructions_revision,
            custom_instructions_sha256=state.custom_instructions_sha256,
        )

    def _audit_generated(
        self,
        db: Session,
        revision: int,
        checksum: str,
        metrics: ExtractionPromptMetrics,
        *,
        force: bool,
        custom_instructions_enabled: bool,
        custom_instructions_revision: int | None,
        custom_instructions_sha256: str | None,
    ) -> None:
        db.add(
            MetadataChangeLog(
                entity_type="ai_extraction_prompt",
                entity_id=None,
                entity_key="extraction_prompt",
                action="prompt_force_regenerated" if force else "prompt_generated",
                new_value_json={
                    "metadata_revision": revision,
                    "prompt_sha256": checksum,
                    "character_count": metrics.character_count,
                    "byte_count": metrics.byte_count,
                    "group_count": metrics.group_count,
                    "field_count": metrics.field_count,
                    "category_option_count": metrics.category_option_count,
                    "custom_instructions_enabled": custom_instructions_enabled,
                    "custom_instructions_revision": custom_instructions_revision,
                    "custom_instructions_sha256": custom_instructions_sha256,
                    "prompt_format_version": CANONICAL_PROMPT_FORMAT_VERSION,
                },
                change_source="ai_prompt",
            )
        )
        db.commit()


extraction_prompt_service = ExtractionPromptService()
