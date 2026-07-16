from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.api import settings as settings_api
from app.database.session import engine, get_db
from app.integrations.openai.credentials import MemoryCredentialStore
from app.integrations.openai.exceptions import OpenAIConfigurationError, OpenAITestError
from app.integrations.openai.service import OpenAISettingsService
from app.main import app
from app.models.audit import MetadataChangeLog
from app.models.settings import OpenAISettings


@pytest.fixture()
def db() -> Session:
    connection = engine.connect()
    transaction = connection.begin()
    session = Session(bind=connection, expire_on_commit=False)
    try:
        yield session
    finally:
        session.close()
        if transaction.is_active:
            transaction.rollback()
        connection.close()


class FakeOpenAIClientFactory:
    def __init__(self, error: OpenAITestError | None = None):
        self.error = error
        self.calls: list[str] = []

    def test_authentication(self, api_key: str) -> None:
        self.calls.append(api_key)
        if self.error:
            raise self.error


def make_service(
    store: MemoryCredentialStore | None = None,
    factory: FakeOpenAIClientFactory | None = None,
) -> OpenAISettingsService:
    return OpenAISettingsService(
        credential_store=store or MemoryCredentialStore(),
        client_factory=factory or FakeOpenAIClientFactory(),
    )


def audit_payloads(db: Session) -> list[dict]:
    rows = db.scalars(select(MetadataChangeLog).where(MetadataChangeLog.entity_type == "openai_settings")).all()
    payloads: list[dict] = []
    for row in rows:
        payloads.append(row.old_value_json or {})
        payloads.append(row.new_value_json or {})
    return payloads


def test_save_new_api_key_trims_masks_and_never_returns_secret(db: Session):
    store = MemoryCredentialStore()
    service = make_service(store)

    status = service.save_api_key(db, "  test-secret-ABCD  ")

    assert store.secret == "test-secret-ABCD"
    assert status["configured"] is True
    assert status["last_four"] == "ABCD"
    assert status["masked_key"].endswith("ABCD")
    assert "test-secret-ABCD" not in str(status)
    assert "test-secret-ABCD" not in str(audit_payloads(db))


def test_blank_and_whitespace_only_keys_are_rejected(db: Session):
    service = make_service()
    with pytest.raises(OpenAIConfigurationError):
        service.save_api_key(db, "   ")


def test_replacing_key_and_save_failure_preserves_old_key(db: Session):
    store = MemoryCredentialStore()
    service = make_service(store)
    service.save_api_key(db, "old-secret-1111")

    store.fail_next_save = True
    with pytest.raises(OpenAIConfigurationError):
        service.save_api_key(db, "new-secret-2222")

    assert store.secret == "old-secret-1111"
    status = service.get_status(db)
    assert status["last_four"] == "1111"

    status = service.save_api_key(db, "new-secret-2222")
    assert store.secret == "new-secret-2222"
    assert status["last_four"] == "2222"
    actions = set(db.scalars(select(MetadataChangeLog.action)).all())
    assert "openai_api_key_replaced" in actions


def test_remove_key_is_idempotent_and_clears_safe_metadata(db: Session):
    store = MemoryCredentialStore()
    service = make_service(store)
    service.save_api_key(db, "secret-ABCD")

    status = service.remove_api_key(db)
    assert status["configured"] is False
    assert status["last_four"] is None
    assert store.secret is None

    status = service.remove_api_key(db)
    assert status["configured"] is False


def test_secure_status_reconciles_stale_database_metadata(db: Session):
    db.execute(delete(OpenAISettings).where(OpenAISettings.provider == "openai"))
    db.flush()

    settings = OpenAISettings(
        provider="openai",
        configured=True,
        credential_reference="JHRRecordManager.OpenAI:openai_api_key",
        key_last_four="ABCD",
        test_status="success",
    )
    db.add(settings)
    db.flush()

    status = make_service(MemoryCredentialStore()).get_status(db)

    assert status["configured"] is False
    assert status["warning"]
    assert db.get(OpenAISettings, settings.id).configured is False
    assert "openai_secure_credential_missing" in set(db.scalars(select(MetadataChangeLog.action)).all())


def test_secure_storage_unavailable_blocks_save(db: Session):
    service = make_service(MemoryCredentialStore(available=False))

    status = service.get_status(db)
    assert status["secure_storage_available"] is False

    with pytest.raises(OpenAIConfigurationError) as exc:
        service.save_api_key(db, "secret-ABCD")
    assert exc.value.code == "OPENAI_SECURE_STORAGE_UNAVAILABLE"
    assert "openai_secure_storage_unavailable" in set(db.scalars(select(MetadataChangeLog.action)).all())


def test_successful_connection_test_uses_stored_key_only(db: Session):
    store = MemoryCredentialStore()
    factory = FakeOpenAIClientFactory()
    service = make_service(store, factory)
    service.save_api_key(db, "stored-secret-ABCD")

    result = service.test_api_key(db)

    assert result["success"] is True
    assert factory.calls == ["stored-secret-ABCD"]
    assert "stored-secret-ABCD" not in str(result)
    assert "openai_api_key_test_succeeded" in set(db.scalars(select(MetadataChangeLog.action)).all())


@pytest.mark.parametrize(
    ("code", "message"),
    [
        ("OPENAI_KEY_INVALID", "The configured OpenAI API key could not be authenticated."),
        ("OPENAI_NETWORK_ERROR", "The application could not reach OpenAI."),
        ("OPENAI_TIMEOUT", "The OpenAI authentication test timed out."),
        ("OPENAI_RATE_LIMITED", "OpenAI rate-limited the authentication test."),
        ("OPENAI_PERMISSION_DENIED", "does not have permission"),
        ("OPENAI_SERVICE_UNAVAILABLE", "OpenAI is temporarily unavailable."),
    ],
)
def test_failed_connection_tests_store_sanitized_status(db: Session, code: str, message: str):
    store = MemoryCredentialStore()
    factory = FakeOpenAIClientFactory(OpenAITestError(code, message))
    service = make_service(store, factory)
    service.save_api_key(db, "stored-secret-ABCD")

    result = service.test_api_key(db)

    assert result["success"] is False
    assert result["error_code"] == code
    assert "stored-secret-ABCD" not in str(result)
    assert "stored-secret-ABCD" not in str(audit_payloads(db))


def test_status_endpoint_never_returns_full_key_and_test_endpoint_accepts_no_key(db: Session):
    store = MemoryCredentialStore()
    factory = FakeOpenAIClientFactory()
    service = make_service(store, factory)
    settings_api.openai_settings_service = service

    def override_db():
        yield db

    app.dependency_overrides[get_db] = override_db
    client = TestClient(app)
    try:
        saved = client.put("/settings/openai/api-key", json={"api_key": "endpoint-secret-WXYZ"})
        assert saved.status_code == 200
        assert "endpoint-secret-WXYZ" not in saved.text

        tested = client.post("/settings/openai/test", json={"api_key": "ignored-secret"})
        assert tested.status_code == 200
        assert factory.calls == ["endpoint-secret-WXYZ"]
        assert "ignored-secret" not in tested.text

        status = client.get("/settings/openai/status")
        assert status.status_code == 200
        assert "endpoint-secret-WXYZ" not in status.text
        assert status.json()["last_four"] == "WXYZ"
    finally:
        app.dependency_overrides.clear()
        settings_api.openai_settings_service = OpenAISettingsService()


def test_openai_settings_entity_ids_are_valid_uuid_when_audited(db: Session):
    service = make_service()
    service.save_api_key(db, "secret-ABCD")
    audit = db.scalar(select(MetadataChangeLog).where(MetadataChangeLog.entity_type == "openai_settings"))
    assert isinstance(audit.entity_id, UUID)
