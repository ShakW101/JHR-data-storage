from __future__ import annotations

from datetime import UTC, datetime
import json
import threading
import time
from typing import Any

from fastapi import UploadFile
from sqlalchemy.orm import Session

from app.ai.config import (
    AI_EXTRACTION_ALLOWED_MIME_TYPES,
    AI_EXTRACTION_MAX_PDF_BYTES,
    AI_EXTRACTION_MODEL,
    AI_EXTRACTION_REASONING_EFFORT,
    AI_EXTRACTION_TIMEOUT_SECONDS,
)
from app.ai.exceptions import AIExtractionError, ExtractionPromptMetadataIncomplete
from app.ai.extraction_prompt_service import ExtractionPromptService, extraction_prompt_service
from app.ai.extraction_schema_builder import ExtractionSchemaBuilder
from app.ai.metadata_revision import get_metadata_revision
from app.ai.openai_file_service import OpenAIFileService
from app.ai.response_validator import ExtractionResponseValidator
from app.ai.schemas import ExtractionFieldWarning, ExtractionUsage, RecordExtractionResult
from app.integrations.openai.client import OpenAIClientFactory
from app.integrations.openai.exceptions import OpenAIConfigurationError
from app.integrations.openai.service import OpenAISettingsService
from app.models.audit import MetadataChangeLog


class RecordExtractionService:
    def __init__(
        self,
        *,
        prompt_service: ExtractionPromptService | None = None,
        schema_builder: ExtractionSchemaBuilder | None = None,
        file_service: OpenAIFileService | None = None,
        response_validator: ExtractionResponseValidator | None = None,
        settings_service: OpenAISettingsService | None = None,
    ) -> None:
        self.prompt_service = prompt_service or extraction_prompt_service
        self.schema_builder = schema_builder or ExtractionSchemaBuilder()
        self.file_service = file_service or OpenAIFileService()
        self.response_validator = response_validator or ExtractionResponseValidator()
        self.settings_service = settings_service or OpenAISettingsService(
            client_factory=OpenAIClientFactory(timeout_seconds=AI_EXTRACTION_TIMEOUT_SECONDS)
        )
        self._active_client_ids: set[str] = set()
        self._active_lock = threading.Lock()

    async def extract(
        self,
        db: Session,
        *,
        pdf: UploadFile | None,
        client_extraction_id: str | None = None,
    ) -> RecordExtractionResult:
        started = time.perf_counter()
        active_id = (client_extraction_id or "").strip() or None
        self._register_active(active_id)
        file_id: str | None = None
        deleted_remote = False
        try:
            content = await self._read_valid_pdf(pdf)
            self._audit(db, "ai_extraction_started", {"pdf_size_bytes": len(content)})
            api_key = self._api_key(db)

            generated_prompt = self._prompt(db)
            metadata_revision = generated_prompt.metadata_revision
            metadata = self.prompt_service.metadata_loader.load_active_metadata(db)
            if metadata.field_count == 0:
                raise AIExtractionError(
                    "AI_EXTRACTION_NO_ELIGIBLE_FIELDS",
                    "No active fields are available for AI extraction.",
                    status_code=409,
                )
            schema = self.schema_builder.build(metadata)
            if get_metadata_revision(db) != metadata_revision:
                raise AIExtractionError(
                    "AI_EXTRACTION_METADATA_CHANGED",
                    "Metadata changed while preparing AI extraction. Run extraction again.",
                    status_code=409,
                )

            client = self.settings_service.client_factory.create_client(api_key)
            response: Any | None = None
            try:
                file_id = self.file_service.upload_pdf(client, filename=pdf.filename if pdf else None, content=content)
                self._audit(db, "openai_pdf_upload_succeeded", {"metadata_revision": metadata_revision})
                response = self.file_service.create_response(
                    client,
                    file_id=file_id,
                    prompt=generated_prompt.prompt,
                    schema=schema,
                )
                self._audit(
                    db,
                    "openai_response_completed",
                    {"metadata_revision": metadata_revision, "prompt_sha256": generated_prompt.prompt_sha256},
                )
            finally:
                if file_id:
                    try:
                        self.file_service.delete_file(client, file_id)
                        deleted_remote = True
                    except Exception:
                        self._audit(
                            db,
                            "openai_temporary_file_deletion_failed",
                            {"metadata_revision": metadata_revision},
                        )

            if response is None:
                raise AIExtractionError(
                    "AI_EXTRACTION_RESPONSE_INVALID",
                    "OpenAI returned no response.",
                    status_code=502,
                )
            if get_metadata_revision(db) != metadata_revision:
                raise AIExtractionError(
                    "AI_EXTRACTION_METADATA_CHANGED",
                    "Metadata changed during AI extraction. Run extraction again.",
                    status_code=409,
                )

            raw = self._parse_response(response)
            validated = self.response_validator.validate(db, raw, metadata)
            usage = _extract_usage(response)
            populated_count = sum(
                value is not None
                for case in validated.cases
                for value in case.values()
            )
            total_values = len(validated.cases) * metadata.field_count
            warning_count = len(validated.warnings)
            status = "completed_with_warnings" if warning_count else "success"
            completion_action = {
                0: "ai_extraction_completed_zero_cases",
                1: "ai_extraction_completed_one_case",
            }.get(validated.number_of_cases, "ai_extraction_completed_multiple_cases")
            self._audit(
                db,
                "ai_extraction_completed_with_warnings" if warning_count else completion_action,
                {
                    "model": AI_EXTRACTION_MODEL,
                    "reasoning_effort": AI_EXTRACTION_REASONING_EFFORT,
                    "metadata_revision": metadata_revision,
                    "prompt_sha256": generated_prompt.prompt_sha256,
                    "field_count": metadata.field_count,
                    "number_of_cases": validated.number_of_cases,
                    "populated_field_count": populated_count,
                    "null_field_count": total_values - populated_count,
                    "warning_count": warning_count,
                    "usage": usage.model_dump(exclude_none=True) if usage else None,
                    "duration_ms": int((time.perf_counter() - started) * 1000),
                    "remote_file_deleted": deleted_remote,
                },
            )
            return RecordExtractionResult(
                status=status,
                number_of_cases=validated.number_of_cases,
                cases=validated.cases,
                warnings=[ExtractionFieldWarning(**warning.__dict__) for warning in validated.warnings],
                metadata_revision=metadata_revision,
                prompt_sha256=generated_prompt.prompt_sha256,
                model=AI_EXTRACTION_MODEL,
                reasoning_effort=AI_EXTRACTION_REASONING_EFFORT,
                usage=usage,
            )
        except AIExtractionError as exc:
            self._audit(db, "ai_extraction_failed", {"error_code": exc.code})
            raise
        finally:
            self._unregister_active(active_id)

    async def _read_valid_pdf(self, pdf: UploadFile | None) -> bytes:
        if pdf is None:
            raise AIExtractionError("AI_EXTRACTION_PDF_REQUIRED", "Choose a PDF before using AI extraction.")
        content_type = (pdf.content_type or "").lower()
        if content_type and content_type not in AI_EXTRACTION_ALLOWED_MIME_TYPES:
            raise AIExtractionError("AI_EXTRACTION_INVALID_PDF", "The selected file is not a valid PDF.")
        data = await pdf.read()
        if not data:
            raise AIExtractionError("AI_EXTRACTION_INVALID_PDF", "The selected file is empty.")
        if len(data) > AI_EXTRACTION_MAX_PDF_BYTES:
            raise AIExtractionError(
                "AI_EXTRACTION_FILE_TOO_LARGE",
                f"The selected PDF is larger than the {AI_EXTRACTION_MAX_PDF_BYTES // (1024 * 1024)} MB limit.",
                status_code=413,
            )
        if not data.startswith(b"%PDF-"):
            raise AIExtractionError("AI_EXTRACTION_INVALID_PDF", "The selected file is not a valid PDF.")
        return data

    def _api_key(self, db: Session) -> str:
        try:
            return self.settings_service.get_api_key(db)
        except OpenAIConfigurationError as exc:
            if exc.code == "OPENAI_SECURE_STORAGE_UNAVAILABLE":
                raise AIExtractionError(
                    "AI_EXTRACTION_SECURE_STORAGE_UNAVAILABLE",
                    "Secure credential storage is unavailable on this system.",
                    status_code=503,
                ) from exc
            raise AIExtractionError(
                "AI_EXTRACTION_KEY_NOT_CONFIGURED",
                "Configure an OpenAI API key in Settings before using AI extraction.",
                status_code=409,
            ) from exc

    def _prompt(self, db: Session):
        try:
            return self.prompt_service.get_prompt(db)
        except ExtractionPromptMetadataIncomplete as exc:
            raise AIExtractionError(
                "AI_EXTRACTION_METADATA_INCOMPLETE",
                "AI extraction is unavailable because some active metadata descriptions are incomplete.",
                status_code=409,
            ) from exc

    def _parse_response(self, response: Any) -> dict[str, Any]:
        status = getattr(response, "status", None)
        if status == "incomplete":
            raise AIExtractionError(
                "AI_EXTRACTION_RESPONSE_INCOMPLETE",
                "The PDF analysis did not complete within the allowed output limit.",
                status_code=502,
            )
        output_text = getattr(response, "output_text", None)
        if not isinstance(output_text, str) or not output_text.strip():
            raise AIExtractionError(
                "AI_EXTRACTION_RESPONSE_INVALID",
                "OpenAI returned a response that could not be safely applied to the record.",
                status_code=502,
            )
        try:
            parsed = json.loads(output_text)
        except json.JSONDecodeError as exc:
            raise AIExtractionError(
                "AI_EXTRACTION_RESPONSE_INVALID",
                "OpenAI returned a response that could not be safely applied to the record.",
                status_code=502,
            ) from exc
        if not isinstance(parsed, dict):
            raise AIExtractionError(
                "AI_EXTRACTION_RESPONSE_INVALID",
                "OpenAI returned a response that could not be safely applied to the record.",
                status_code=502,
            )
        return parsed

    def _register_active(self, active_id: str | None) -> None:
        if not active_id:
            return
        with self._active_lock:
            if active_id in self._active_client_ids:
                raise AIExtractionError(
                    "AI_EXTRACTION_DUPLICATE_REQUEST",
                    "This extraction request is already running.",
                    status_code=409,
                )
            self._active_client_ids.add(active_id)

    def _unregister_active(self, active_id: str | None) -> None:
        if not active_id:
            return
        with self._active_lock:
            self._active_client_ids.discard(active_id)

    def _audit(self, db: Session, action: str, safe_metadata: dict[str, Any] | None = None) -> None:
        db.add(
            MetadataChangeLog(
                entity_type="ai_record_extraction",
                entity_id=None,
                entity_key="new_record",
                action=action,
                new_value_json=safe_metadata,
                changed_at=datetime.now(UTC),
                change_source="ai_extraction",
            )
        )
        db.commit()


def _extract_usage(response: Any) -> ExtractionUsage | None:
    usage = getattr(response, "usage", None)
    if usage is None:
        return None
    input_details = getattr(usage, "input_tokens_details", None)
    output_details = getattr(usage, "output_tokens_details", None)
    result = ExtractionUsage(
        input_tokens=_attr(usage, "input_tokens"),
        cached_input_tokens=_attr(input_details, "cached_tokens"),
        output_tokens=_attr(usage, "output_tokens"),
        reasoning_tokens=_attr(output_details, "reasoning_tokens"),
        total_tokens=_attr(usage, "total_tokens"),
    )
    if not result.model_dump(exclude_none=True):
        return None
    return result


def _attr(source: Any, name: str) -> int | None:
    if source is None:
        return None
    value = getattr(source, name, None)
    return value if isinstance(value, int) else None


record_extraction_service = RecordExtractionService()
