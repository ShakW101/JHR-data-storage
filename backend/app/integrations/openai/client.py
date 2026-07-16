from __future__ import annotations

from app.integrations.openai.exceptions import OpenAITestError
from app.integrations.openai.redaction import safe_error_message


class OpenAIClientFactory:
    def __init__(self, *, timeout_seconds: float = 10.0):
        self.timeout_seconds = timeout_seconds

    def create_client(self, api_key: str):
        try:
            from openai import OpenAI
        except Exception as exc:
            raise OpenAITestError(
                "OPENAI_TEST_FAILED",
                "The OpenAI Python SDK is not installed in the backend environment.",
            ) from exc
        return OpenAI(api_key=api_key, timeout=self.timeout_seconds, max_retries=0)

    def test_authentication(self, api_key: str) -> None:
        try:
            client = self.create_client(api_key)
            client.models.list()
        except Exception as exc:
            raise _map_openai_exception(exc, api_key=api_key) from exc


def _map_openai_exception(exc: Exception, *, api_key: str) -> OpenAITestError:
    status_code = getattr(exc, "status_code", None)
    class_name = exc.__class__.__name__.lower()
    message = safe_error_message(str(exc), api_key=api_key)

    if status_code == 401:
        return OpenAITestError(
            "OPENAI_KEY_INVALID",
            "The configured OpenAI API key could not be authenticated.",
        )
    if status_code == 403:
        return OpenAITestError(
            "OPENAI_PERMISSION_DENIED",
            "The configured OpenAI API key authenticated but does not have permission for this request.",
        )
    if status_code == 429:
        return OpenAITestError(
            "OPENAI_RATE_LIMITED",
            "OpenAI rate-limited the authentication test. Try again later.",
        )
    if status_code in {500, 502, 503, 504}:
        return OpenAITestError(
            "OPENAI_SERVICE_UNAVAILABLE",
            "OpenAI is temporarily unavailable. Try again later.",
        )
    if "timeout" in class_name:
        return OpenAITestError("OPENAI_TIMEOUT", "The OpenAI authentication test timed out.")
    if "connection" in class_name or "network" in class_name:
        return OpenAITestError(
            "OPENAI_NETWORK_ERROR",
            "The application could not reach OpenAI. Check the internet connection and try again.",
        )
    return OpenAITestError(
        "OPENAI_TEST_FAILED",
        message or "The OpenAI authentication test failed unexpectedly.",
    )
