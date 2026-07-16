from __future__ import annotations

from io import BytesIO
import re
from typing import Any

from app.ai.config import (
    AI_EXTRACTION_MAX_OUTPUT_TOKENS,
    AI_EXTRACTION_MODEL,
    AI_EXTRACTION_PDF_DETAIL,
    AI_EXTRACTION_REASONING_EFFORT,
)
from app.ai.exceptions import AIExtractionError
from app.integrations.openai.client import _map_openai_exception


class OpenAIFileService:
    def upload_pdf(self, client: Any, *, filename: str | None, content: bytes) -> str:
        safe_filename = sanitize_filename(filename)
        try:
            uploaded = client.files.create(
                file=(safe_filename, BytesIO(content), "application/pdf"),
                purpose="user_data",
            )
        except Exception as exc:
            raise _extraction_error_from_openai(exc, default_code="AI_EXTRACTION_FILE_UPLOAD_FAILED") from exc
        file_id = getattr(uploaded, "id", None)
        if not file_id:
            raise AIExtractionError(
                "AI_EXTRACTION_FILE_UPLOAD_FAILED",
                "OpenAI did not return a file identifier for the uploaded PDF.",
            )
        return str(file_id)

    def create_response(
        self,
        client: Any,
        *,
        file_id: str,
        prompt: str,
        schema: dict[str, object],
    ) -> Any:
        try:
            return client.responses.create(
                model=AI_EXTRACTION_MODEL,
                reasoning={"effort": AI_EXTRACTION_REASONING_EFFORT},
                input=[
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "input_file",
                                "file_id": file_id,
                                "detail": AI_EXTRACTION_PDF_DETAIL,
                            },
                            {
                                "type": "input_text",
                                "text": prompt,
                            },
                        ],
                    }
                ],
                text={
                    "format": {
                        "type": "json_schema",
                        "name": "jhr_record_extraction",
                        "strict": True,
                        "schema": schema,
                    }
                },
                max_output_tokens=AI_EXTRACTION_MAX_OUTPUT_TOKENS,
                store=False,
            )
        except Exception as exc:
            raise _extraction_error_from_openai(exc) from exc

    def delete_file(self, client: Any, file_id: str) -> None:
        client.files.delete(file_id)


def sanitize_filename(filename: str | None) -> str:
    name = (filename or "selected.pdf").strip().replace("\\", "_").replace("/", "_")
    name = re.sub(r"[^A-Za-z0-9._ -]+", "_", name)
    name = name[:120].strip(" ._")
    if not name.lower().endswith(".pdf"):
        name = f"{name or 'selected'}.pdf"
    return name or "selected.pdf"


def _extraction_error_from_openai(
    exc: Exception,
    *,
    default_code: str = "AI_EXTRACTION_OPENAI_UNAVAILABLE",
) -> AIExtractionError:
    mapped = _map_openai_exception(exc, api_key="")
    code_map = {
        "OPENAI_KEY_INVALID": "AI_EXTRACTION_KEY_NOT_CONFIGURED",
        "OPENAI_PERMISSION_DENIED": "AI_EXTRACTION_OPENAI_PERMISSION_DENIED",
        "OPENAI_RATE_LIMITED": "AI_EXTRACTION_OPENAI_RATE_LIMITED",
        "OPENAI_SERVICE_UNAVAILABLE": "AI_EXTRACTION_OPENAI_UNAVAILABLE",
        "OPENAI_TIMEOUT": "AI_EXTRACTION_OPENAI_TIMEOUT",
        "OPENAI_NETWORK_ERROR": "AI_EXTRACTION_OPENAI_UNAVAILABLE",
    }
    code = code_map.get(mapped.code, default_code)
    status_code = 429 if code == "AI_EXTRACTION_OPENAI_RATE_LIMITED" else 400
    if code in {"AI_EXTRACTION_OPENAI_TIMEOUT", "AI_EXTRACTION_OPENAI_UNAVAILABLE"}:
        status_code = 503
    if code == "AI_EXTRACTION_OPENAI_PERMISSION_DENIED":
        status_code = 403
    return AIExtractionError(code, str(mapped), status_code=status_code)
