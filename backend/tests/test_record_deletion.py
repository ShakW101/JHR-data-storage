from datetime import UTC, datetime, timedelta
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session
import pytest

from app.database.session import engine, get_db
from app.main import app
from app.models.audit import MetadataChangeLog, RecordChangeLog
from app.models.records import Record
from app.services.deleted_record_service import DELETED_RECORD_RETENTION_DAYS, deleted_record_retention_service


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


@pytest.fixture()
def client(db: Session) -> TestClient:
    def override_db():
        yield db

    app.dependency_overrides[get_db] = override_db
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()


def create_record(db: Session, identifier: str) -> Record:
    record = Record(record_identifier=identifier)
    db.add(record)
    db.flush()
    return record


def audit_actions(db: Session, record: Record) -> list[str]:
    return list(
        db.scalars(
            select(RecordChangeLog.action)
            .where(RecordChangeLog.record_id == record.id)
            .order_by(RecordChangeLog.changed_at)
        )
    )


def test_soft_delete_existing_record_audits_and_preserves_other_record(db: Session, client: TestClient):
    record = create_record(db, "JHR-DELETE-0042")
    other = create_record(db, "JHR-DELETE-0043")

    response = client.post(f"/records/{record.id}/soft-delete")

    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["record_identifier"] == "JHR-DELETE-0042"
    assert payload["is_deleted"] is True
    assert payload["deleted_at"] is not None
    db.refresh(record)
    db.refresh(other)
    assert record.is_deleted is True
    assert record.deleted_at is not None
    assert record.version == 2
    assert other.is_deleted is False
    assert other.deleted_at is None
    assert audit_actions(db, record) == ["record_soft_deleted"]
    assert audit_actions(db, other) == []


def test_soft_delete_missing_record_returns_404(client: TestClient):
    response = client.post(f"/records/{uuid4()}/soft-delete")

    assert response.status_code == 404
    assert response.json()["detail"]["error_code"] == "record_not_found"


def test_repeated_soft_delete_is_idempotent_and_does_not_duplicate_audit(db: Session, client: TestClient):
    record = create_record(db, "JHR-DELETE-REPEAT")

    first = client.post(f"/records/{record.id}/soft-delete")
    second = client.post(f"/records/{record.id}/soft-delete")

    assert first.status_code == 200, first.text
    assert second.status_code == 200, second.text
    db.refresh(record)
    assert record.is_deleted is True
    assert record.version == 2
    assert audit_actions(db, record) == ["record_soft_deleted"]


def test_deleted_records_endpoint_excludes_active_records_and_returns_expiry(db: Session, client: TestClient):
    active = create_record(db, "JHR-ACTIVE")
    deleted = create_record(db, "JHR-DELETED")
    client.post(f"/records/{deleted.id}/soft-delete")
    deleted.deleted_at = datetime.now(UTC) - timedelta(days=5)
    db.commit()

    response = client.get("/records/deleted")

    assert response.status_code == 200, response.text
    payload = response.json()
    identifiers = [item["record_identifier"] for item in payload["items"]]
    assert "JHR-DELETED" in identifiers
    assert "JHR-ACTIVE" not in identifiers
    item = next(item for item in payload["items"] if item["record_identifier"] == "JHR-DELETED")
    assert item["deleted_at"]
    assert item["expires_at"]
    assert 0 < item["days_remaining"] <= DELETED_RECORD_RETENTION_DAYS
    assert item["is_expired"] is False
    db.refresh(active)
    assert active.is_deleted is False


def test_deleted_record_detail_excludes_active_records(db: Session, client: TestClient):
    active = create_record(db, "JHR-ACTIVE-DETAIL")
    deleted = create_record(db, "JHR-DELETED-DETAIL")
    client.post(f"/records/{deleted.id}/soft-delete")

    active_response = client.get(f"/records/deleted/{active.id}")
    deleted_response = client.get(f"/records/deleted/{deleted.id}")

    assert active_response.status_code == 404
    assert deleted_response.status_code == 200
    assert deleted_response.json()["record_identifier"] == "JHR-DELETED-DETAIL"


def test_permanent_delete_removes_soft_deleted_record_and_preserves_tombstone(db: Session, client: TestClient):
    record = create_record(db, "JHR-PERMANENT")
    client.post(f"/records/{record.id}/soft-delete")

    response = client.delete(f"/records/{record.id}/permanent")

    assert response.status_code == 200, response.text
    assert response.json()["record_identifier"] == "JHR-PERMANENT"
    assert db.get(Record, record.id) is None
    tombstone = db.scalar(
        select(MetadataChangeLog).where(
            MetadataChangeLog.entity_type == "record",
            MetadataChangeLog.entity_key == "JHR-PERMANENT",
            MetadataChangeLog.action == "record_permanently_deleted",
        )
    )
    assert tombstone is not None


def test_permanent_delete_rejects_active_record(db: Session, client: TestClient):
    record = create_record(db, "JHR-ACTIVE-PERMANENT")

    response = client.delete(f"/records/{record.id}/permanent")

    assert response.status_code == 409
    assert response.json()["detail"]["error_code"] == "record_not_deleted"
    assert db.get(Record, record.id) is not None


def test_delete_all_removes_only_soft_deleted_records(db: Session, client: TestClient):
    db.query(Record).filter(Record.is_deleted.is_(True)).update({Record.is_deleted: False, Record.deleted_at: None})
    db.flush()
    active = create_record(db, "JHR-ACTIVE-DELETE-ALL")
    deleted_a = create_record(db, "JHR-DELETED-ALL-A")
    deleted_b = create_record(db, "JHR-DELETED-ALL-B")
    client.post(f"/records/{deleted_a.id}/soft-delete")
    client.post(f"/records/{deleted_b.id}/soft-delete")

    response = client.delete("/records/deleted")

    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["requested_count"] >= 2
    assert payload["failed_count"] == 0
    assert db.get(Record, deleted_a.id) is None
    assert db.get(Record, deleted_b.id) is None
    assert db.get(Record, active.id) is not None


def test_retention_cleanup_purges_records_at_least_30_days_old(db: Session):
    fresh = create_record(db, "JHR-RETENTION-FRESH")
    expired = create_record(db, "JHR-RETENTION-EXPIRED")
    fresh.is_deleted = True
    fresh.deleted_at = datetime.now(UTC) - timedelta(days=DELETED_RECORD_RETENTION_DAYS - 1)
    expired.is_deleted = True
    expired.deleted_at = datetime.now(UTC) - timedelta(days=DELETED_RECORD_RETENTION_DAYS)
    db.commit()

    result = deleted_record_retention_service.purge_expired_records(db)

    assert result.deleted_count >= 1
    assert db.get(Record, fresh.id) is not None
    assert db.get(Record, expired.id) is None
