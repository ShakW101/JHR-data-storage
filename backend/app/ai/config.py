from __future__ import annotations

AI_EXTRACTION_ALLOWED_MIME_TYPES = {
    "application/pdf",
    "application/x-pdf",
    "application/octet-stream",
}
AI_EXTRACTION_MAX_PDF_BYTES = 25 * 1024 * 1024
AI_EXTRACTION_MODEL = "gpt-5.4"
AI_EXTRACTION_REASONING_EFFORT = "medium"
AI_EXTRACTION_MAX_OUTPUT_TOKENS = 4000
AI_EXTRACTION_PDF_DETAIL = "auto"
AI_EXTRACTION_TIMEOUT_SECONDS = 90.0
