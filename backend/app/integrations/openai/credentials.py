from __future__ import annotations

from typing import Protocol

from app.integrations.openai.exceptions import OpenAIConfigurationError

OPENAI_CREDENTIAL_SERVICE = "JHRRecordManager.OpenAI"
OPENAI_CREDENTIAL_ACCOUNT = "openai_api_key"
OPENAI_CREDENTIAL_REFERENCE = f"{OPENAI_CREDENTIAL_SERVICE}:{OPENAI_CREDENTIAL_ACCOUNT}"


class CredentialStore(Protocol):
    def is_available(self) -> bool:
        ...

    def save(self, secret: str) -> None:
        ...

    def get(self) -> str | None:
        ...

    def remove(self) -> None:
        ...


class KeyringCredentialStore:
    service_name = OPENAI_CREDENTIAL_SERVICE
    account_name = OPENAI_CREDENTIAL_ACCOUNT

    def is_available(self) -> bool:
        try:
            import keyring

            backend = keyring.get_keyring()
            return backend is not None
        except Exception:
            return False

    def save(self, secret: str) -> None:
        try:
            import keyring

            keyring.set_password(self.service_name, self.account_name, secret)
        except Exception as exc:
            raise OpenAIConfigurationError(
                "OPENAI_SECURE_STORAGE_UNAVAILABLE",
                "Secure credential storage is unavailable on this system.",
            ) from exc

    def get(self) -> str | None:
        try:
            import keyring

            return keyring.get_password(self.service_name, self.account_name)
        except Exception as exc:
            raise OpenAIConfigurationError(
                "OPENAI_SECURE_STORAGE_UNAVAILABLE",
                "Secure credential storage is unavailable on this system.",
            ) from exc

    def remove(self) -> None:
        try:
            import keyring

            keyring.delete_password(self.service_name, self.account_name)
        except Exception as exc:
            if exc.__class__.__name__ == "PasswordDeleteError":
                return
            raise OpenAIConfigurationError(
                "OPENAI_SECURE_STORAGE_UNAVAILABLE",
                "Secure credential storage is unavailable on this system.",
            ) from exc


class MemoryCredentialStore:
    def __init__(self, *, available: bool = True):
        self.available = available
        self.secret: str | None = None
        self.fail_next_save = False

    def is_available(self) -> bool:
        return self.available

    def save(self, secret: str) -> None:
        if not self.available or self.fail_next_save:
            self.fail_next_save = False
            raise OpenAIConfigurationError(
                "OPENAI_SECURE_STORAGE_UNAVAILABLE",
                "Secure credential storage is unavailable on this system.",
            )
        self.secret = secret

    def get(self) -> str | None:
        if not self.available:
            raise OpenAIConfigurationError(
                "OPENAI_SECURE_STORAGE_UNAVAILABLE",
                "Secure credential storage is unavailable on this system.",
            )
        return self.secret

    def remove(self) -> None:
        if not self.available:
            raise OpenAIConfigurationError(
                "OPENAI_SECURE_STORAGE_UNAVAILABLE",
                "Secure credential storage is unavailable on this system.",
            )
        self.secret = None
