from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.integrations.openai.client import OpenAIClientFactory
from app.integrations.openai.credentials import (
    OPENAI_CREDENTIAL_REFERENCE,
    CredentialStore,
    KeyringCredentialStore,
)
from app.integrations.openai.exceptions import OpenAIConfigurationError, OpenAITestError
from app.models.settings import OpenAISettings
from app.services.metadata_service import write_metadata_log

PROVIDER = "openai"
STATUS_NOT_CONFIGURED = "not_configured"
STATUS_NOT_TESTED = "not_tested"
STATUS_SUCCESS = "success"
STATUS_FAILED = "failed"
STATUS_SECURE_STORAGE_UNAVAILABLE = "secure_storage_unavailable"
MAX_API_KEY_LENGTH = 4096
BULLET = "\u2022"


class OpenAISettingsService:
    def __init__(
        self,
        credential_store: CredentialStore | None = None,
        client_factory: OpenAIClientFactory | None = None,
    ):
        self.credential_store = credential_store or KeyringCredentialStore()
        self.client_factory = client_factory or OpenAIClientFactory()

    def get_status(self, db: Session) -> dict:
        settings = self._get_settings(db, create=False)
        secure_available = self.credential_store.is_available()
        if not secure_available:
            return self._status_dict(
                settings,
                configured=False,
                secure_storage_available=False,
                warning="Secure credential storage is unavailable on this system.",
            )

        if settings and settings.configured:
            try:
                api_key = self.credential_store.get()
            except OpenAIConfigurationError:
                return self._status_dict(
                    settings,
                    configured=False,
                    secure_storage_available=False,
                    warning="Secure credential storage is unavailable on this system.",
                )
            if not api_key:
                self._mark_missing_credential(db, settings)
                return self._status_dict(
                    settings,
                    configured=False,
                    secure_storage_available=True,
                    warning="The saved OpenAI credential is missing. Configure the key again.",
                )

        return self._status_dict(
            settings,
            configured=bool(settings and settings.configured),
            secure_storage_available=True,
        )

    def save_api_key(self, db: Session, api_key: str) -> dict:
        trimmed = _validate_api_key(api_key)
        if not self.credential_store.is_available():
            settings = self._get_settings(db, create=True)
            self._audit_security_event(
                db,
                settings,
                action="openai_secure_storage_unavailable",
                error_code="OPENAI_SECURE_STORAGE_UNAVAILABLE",
            )
            raise OpenAIConfigurationError(
                "OPENAI_SECURE_STORAGE_UNAVAILABLE",
                "Secure credential storage is unavailable on this system.",
            )
        settings = self._get_settings(db, create=True)
        old_secret = self.credential_store.get()
        was_configured = bool(settings.configured and old_secret)
        old_last_four = settings.key_last_four
        now = datetime.now(UTC)
        self.credential_store.save(trimmed)
        try:
            settings.provider = PROVIDER
            settings.credential_reference = OPENAI_CREDENTIAL_REFERENCE
            settings.configured = True
            settings.key_last_four = trimmed[-4:]
            settings.configured_at = settings.configured_at or now
            settings.last_replaced_at = now if was_configured else None
            settings.last_tested_at = None
            settings.test_status = STATUS_NOT_TESTED
            settings.last_test_error_code = None
            settings.last_test_error_message = None
            write_metadata_log(
                db,
                entity_type="openai_settings",
                entity_id=settings.id,
                entity_key=PROVIDER,
                action="openai_api_key_replaced" if was_configured else "openai_api_key_configured",
                old_value={"configured": was_configured, "last_four": old_last_four if was_configured else None},
                new_value={"configured": True, "last_four": settings.key_last_four},
                change_source="settings",
            )
            db.commit()
        except Exception:
            db.rollback()
            self._restore_secret(old_secret)
            raise
        return self.get_status(db)

    def remove_api_key(self, db: Session) -> dict:
        if not self.credential_store.is_available():
            settings = self._get_settings(db, create=True)
            self._audit_security_event(
                db,
                settings,
                action="openai_secure_storage_unavailable",
                error_code="OPENAI_SECURE_STORAGE_UNAVAILABLE",
            )
            raise OpenAIConfigurationError(
                "OPENAI_SECURE_STORAGE_UNAVAILABLE",
                "Secure credential storage is unavailable on this system.",
            )
        settings = self._get_settings(db, create=True)
        old_last_four = settings.key_last_four
        self.credential_store.remove()
        settings.credential_reference = None
        settings.configured = False
        settings.key_last_four = None
        settings.last_tested_at = None
        settings.test_status = STATUS_NOT_CONFIGURED
        settings.last_test_error_code = None
        settings.last_test_error_message = None
        write_metadata_log(
            db,
            entity_type="openai_settings",
            entity_id=settings.id,
            entity_key=PROVIDER,
            action="openai_api_key_removed",
            old_value={"configured": True, "last_four": old_last_four},
            new_value={"configured": False},
            change_source="settings",
        )
        db.commit()
        return self.get_status(db)

    def test_api_key(self, db: Session) -> dict:
        settings = self._get_settings(db, create=True)
        if not self.credential_store.is_available():
            self._audit_security_event(
                db,
                settings,
                action="openai_secure_storage_unavailable",
                error_code="OPENAI_SECURE_STORAGE_UNAVAILABLE",
            )
            self._record_test_result(
                db,
                settings,
                success=False,
                error_code="OPENAI_SECURE_STORAGE_UNAVAILABLE",
                message="Secure credential storage is unavailable on this system.",
                action="openai_api_key_test_failed",
            )
            raise OpenAIConfigurationError(
                "OPENAI_SECURE_STORAGE_UNAVAILABLE",
                "Secure credential storage is unavailable on this system.",
            )
        api_key = self.credential_store.get()
        if not settings.configured or not api_key:
            self._mark_missing_credential(db, settings)
            raise OpenAIConfigurationError(
                "OPENAI_KEY_NOT_CONFIGURED",
                "No OpenAI API key is configured.",
            )

        try:
            self.client_factory.test_authentication(api_key)
        except OpenAITestError as exc:
            tested_at = self._record_test_result(
                db,
                settings,
                success=False,
                error_code=exc.code,
                message=str(exc),
                action="openai_api_key_test_failed",
            )
            return {
                "success": False,
                "tested_at": tested_at,
                "error_code": exc.code,
                "message": str(exc),
                "status": self.get_status(db),
            }

        tested_at = self._record_test_result(
            db,
            settings,
            success=True,
            error_code=None,
            message=None,
            action="openai_api_key_test_succeeded",
        )
        return {
            "success": True,
            "tested_at": tested_at,
            "error_code": None,
            "message": (
                "The OpenAI API key was authenticated successfully. Model access and available "
                "API balance will be checked when AI extraction is configured."
            ),
            "status": self.get_status(db),
        }

    def get_api_key(self, db: Session) -> str:
        settings = self._get_settings(db, create=True)
        if not self.credential_store.is_available():
            self._audit_security_event(
                db,
                settings,
                action="openai_secure_storage_unavailable",
                error_code="OPENAI_SECURE_STORAGE_UNAVAILABLE",
            )
            raise OpenAIConfigurationError(
                "OPENAI_SECURE_STORAGE_UNAVAILABLE",
                "Secure credential storage is unavailable on this system.",
            )
        api_key = self.credential_store.get()
        if not settings.configured or not api_key:
            self._mark_missing_credential(db, settings)
            raise OpenAIConfigurationError(
                "OPENAI_KEY_NOT_CONFIGURED",
                "No OpenAI API key is configured.",
            )
        return api_key

    def _record_test_result(
        self,
        db: Session,
        settings: OpenAISettings,
        *,
        success: bool,
        error_code: str | None,
        message: str | None,
        action: str,
    ) -> datetime:
        tested_at = datetime.now(UTC)
        settings.last_tested_at = tested_at
        settings.test_status = STATUS_SUCCESS if success else STATUS_FAILED
        settings.last_test_error_code = error_code
        settings.last_test_error_message = message
        write_metadata_log(
            db,
            entity_type="openai_settings",
            entity_id=settings.id,
            entity_key=PROVIDER,
            action=action,
            old_value=None,
            new_value={"success": success, "error_code": error_code, "last_four": settings.key_last_four},
            change_source="settings",
        )
        db.commit()
        return tested_at

    def _audit_security_event(
        self,
        db: Session,
        settings: OpenAISettings,
        *,
        action: str,
        error_code: str,
    ) -> None:
        write_metadata_log(
            db,
            entity_type="openai_settings",
            entity_id=settings.id,
            entity_key=PROVIDER,
            action=action,
            old_value=None,
            new_value={"error_code": error_code, "last_four": settings.key_last_four},
            change_source="settings",
        )
        db.commit()

    def _mark_missing_credential(self, db: Session, settings: OpenAISettings) -> None:
        old_last_four = settings.key_last_four
        settings.configured = False
        settings.credential_reference = None
        settings.key_last_four = None
        settings.test_status = STATUS_NOT_CONFIGURED
        settings.last_test_error_code = "OPENAI_KEY_NOT_CONFIGURED"
        settings.last_test_error_message = "The saved OpenAI credential is missing."
        write_metadata_log(
            db,
            entity_type="openai_settings",
            entity_id=settings.id,
            entity_key=PROVIDER,
            action="openai_secure_credential_missing",
            old_value={"configured": True, "last_four": old_last_four},
            new_value={"configured": False},
            change_source="settings",
        )
        db.commit()

    def _get_settings(self, db: Session, *, create: bool) -> OpenAISettings | None:
        settings = db.scalar(select(OpenAISettings).where(OpenAISettings.provider == PROVIDER))
        if not settings and create:
            settings = OpenAISettings(provider=PROVIDER, configured=False, test_status=STATUS_NOT_CONFIGURED)
            db.add(settings)
            db.flush()
        return settings

    def _status_dict(
        self,
        settings: OpenAISettings | None,
        *,
        configured: bool,
        secure_storage_available: bool,
        warning: str | None = None,
    ) -> dict:
        last_four = settings.key_last_four if configured and settings else None
        test_status = settings.test_status if settings else STATUS_NOT_CONFIGURED
        if not secure_storage_available:
            test_status = STATUS_SECURE_STORAGE_UNAVAILABLE
        return {
            "configured": configured,
            "masked_key": mask_key(last_four),
            "last_four": last_four,
            "configured_at": settings.configured_at if settings else None,
            "last_replaced_at": settings.last_replaced_at if settings else None,
            "last_tested_at": settings.last_tested_at if settings else None,
            "test_status": test_status,
            "last_test_error": self._safe_last_error(settings, configured=configured),
            "last_test_error_code": settings.last_test_error_code if settings else None,
            "secure_storage_available": secure_storage_available,
            "warning": warning,
        }

    def _restore_secret(self, old_secret: str | None) -> None:
        try:
            if old_secret:
                self.credential_store.save(old_secret)
            else:
                self.credential_store.remove()
        except Exception:
            return

    def _safe_last_error(self, settings: OpenAISettings | None, *, configured: bool) -> str | None:
        if not settings:
            return None
        if not configured or settings.test_status == STATUS_FAILED:
            return settings.last_test_error_message
        return None


def mask_key(last_four: str | None) -> str | None:
    return f"{BULLET * 12}{last_four}" if last_four else None


def _validate_api_key(api_key: str) -> str:
    trimmed = api_key.strip()
    if not trimmed:
        raise OpenAIConfigurationError("OPENAI_KEY_NOT_CONFIGURED", "An OpenAI API key is required.")
    if len(trimmed) > MAX_API_KEY_LENGTH:
        raise OpenAIConfigurationError(
            "OPENAI_TEST_FAILED",
            f"OpenAI API key must be {MAX_API_KEY_LENGTH} characters or fewer.",
        )
    return trimmed
