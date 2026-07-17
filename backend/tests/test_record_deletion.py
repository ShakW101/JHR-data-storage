from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session
import pytest

from app.database.session import engine, get_db
from app.main import app
from app.models.audit import RecordChangeLog
from app.models.records import Record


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
