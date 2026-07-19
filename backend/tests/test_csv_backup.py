import csv
from datetime import UTC, datetime, timedelta
from io import StringIO
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.database.session import engine, get_db
from app.main import app
from app.models.audit import MetadataChangeLog
from app.models.metadata import FieldDefinition, FieldGroup, FieldType
from app.models.settings import AppSetting
from app.schemas.metadata import FieldDefinitionCreate
from app.schemas.records import FieldValueInput, RecordCreate
from app.services import csv_backup_service, metadata_service, record_service


@pytest.fixture()
def db() -> Session:
    connection = engine.connect()
    transaction = connection.begin()
    session = Session(bind=connection, expire_on_commit=False)
    session.execute(
        delete(AppSetting).where(
            AppSetting.setting_key.in_(
                [
                    csv_backup_service.BACKUP_DIRECTORY_KEY,
                    csv_backup_service.BACKUP_FREQUENCY_KEY,
                    csv_backup_service.LAST_SUCCESSFUL_BACKUP_AT_KEY,
                ]
            )
        )
    )
    session.flush()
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


def _type_id(db: Session, key: str):
    value = db.scalar(select(FieldType.id).where(FieldType.type_key == key))
    assert value is not None
    return value


def _group_id(db: Session):
    value = db.scalar(select(FieldGroup.id).where(FieldGroup.group_key == "general"))
    assert value is not None
    return value


def _create_text_field(db: Session) -> FieldDefinition:
    suffix = uuid4().hex[:8]
    return metadata_service.create_field_definition(
        db,
        FieldDefinitionCreate(
            field_key=f"backup_text_{suffix}",
            display_name=f"Backup Text {suffix}",
            description=f"Backup regression field {suffix}.",
            field_type_id=_type_id(db, "text"),
            field_group_id=_group_id(db),
            is_active=True,
        ),
    )


def _set_backup_directory(db: Session, path) -> None:
    setting = db.get(AppSetting, csv_backup_service.BACKUP_DIRECTORY_KEY)
    if setting is None:
        setting = AppSetting(setting_key=csv_backup_service.BACKUP_DIRECTORY_KEY, setting_value=str(path))
        db.add(setting)
    else:
        setting.setting_value = str(path)
    db.flush()


def _set_backup_frequency(db: Session, value: str) -> None:
    setting = db.get(AppSetting, csv_backup_service.BACKUP_FREQUENCY_KEY)
    if setting is None:
        setting = AppSetting(setting_key=csv_backup_service.BACKUP_FREQUENCY_KEY, setting_value=value)
        db.add(setting)
    else:
        setting.setting_value = value
    db.flush()


def _read_backup(result: csv_backup_service.CsvBackupResult) -> list[dict[str, str]]:
    return list(csv.DictReader(StringIO(open(result.path, encoding="utf-8", newline="").read())))


def test_default_backup_settings(db: Session):
    settings = csv_backup_service.csv_backup_service.get_settings(db)

    assert settings.backup_directory == csv_backup_service.DEFAULT_BACKUP_DIRECTORY
    assert settings.backup_frequency == "never"
    assert settings.last_successful_backup_at is None


def test_manual_backup_creates_csv_with_active_records_fields_and_pdf_filename(db: Session, tmp_path):
    _set_backup_directory(db, tmp_path)
    field = _create_text_field(db)
    active = record_service.create_record(
        db,
        RecordCreate(values=[FieldValueInput(field_key=field.field_key, value="kept")]),
    )
    active.pdf_filename = f"{active.record_identifier}.pdf"
    active.pdf_path = str(tmp_path / active.pdf_filename)
    deleted = record_service.create_record(
        db,
        RecordCreate(values=[FieldValueInput(field_key=field.field_key, value="deleted")]),
    )
    record_service.soft_delete_record(db, deleted.id)

    result = csv_backup_service.csv_backup_service.create_manual_backup(db)

    assert result.filename.startswith("jhr_records_backup_")
    assert result.filename.endswith(".csv")
    assert (tmp_path / result.filename).is_file()
    rows = _read_backup(result)
    row = next(item for item in rows if item["Record Identifier"] == active.record_identifier)
    assert row["PDF Filename"] == active.pdf_filename
    assert row[field.display_name] == "kept"
    assert str(tmp_path) not in row["PDF Filename"]
    assert deleted.record_identifier not in {item["Record Identifier"] for item in rows}
    assert db.get(AppSetting, csv_backup_service.LAST_SUCCESSFUL_BACKUP_AT_KEY) is not None


def test_failed_backup_does_not_update_last_successful_timestamp(db: Session, tmp_path):
    invalid_folder = tmp_path / "not-a-folder"
    invalid_folder.write_text("not a directory", encoding="utf-8")
    _set_backup_directory(db, invalid_folder)

    with pytest.raises(csv_backup_service.CsvBackupError):
        csv_backup_service.csv_backup_service.create_manual_backup(db)

    assert db.get(AppSetting, csv_backup_service.LAST_SUCCESSFUL_BACKUP_AT_KEY) is None
    actions = list(db.scalars(select(MetadataChangeLog.action).where(MetadataChangeLog.entity_type == "csv_backup")).all())
    assert "manual_backup_started" in actions
    assert "manual_backup_failed" in actions


def test_never_disables_automatic_backup(db: Session, tmp_path):
    _set_backup_directory(db, tmp_path)
    _set_backup_frequency(db, "never")

    assert csv_backup_service.csv_backup_service.run_if_due(db) is None
    assert list(tmp_path.glob("*.csv")) == []


@pytest.mark.parametrize(
    ("frequency", "age_days", "expected_due"),
    [
        ("daily", 1, True),
        ("daily", 0, False),
        ("every_3_days", 3, True),
        ("every_3_days", 2, False),
        ("weekly", 7, True),
        ("weekly", 6, False),
        ("monthly", 30, True),
        ("monthly", 29, False),
    ],
)
def test_backup_due_logic(frequency: str, age_days: int, expected_due: bool):
    now = datetime(2026, 7, 17, tzinfo=UTC)
    settings = csv_backup_service.CsvBackupSettings(
        backup_directory=csv_backup_service.DEFAULT_BACKUP_DIRECTORY,
        backup_frequency=frequency,
        last_successful_backup_at=now - timedelta(days=age_days),
    )

    assert csv_backup_service.csv_backup_service.is_due(settings, now=now) is expected_due


def test_existing_backups_are_not_overwritten_and_missing_folder_is_created(db: Session, tmp_path):
    folder = tmp_path / "missing"
    field = _create_text_field(db)
    record_service.create_record(db, RecordCreate(values=[FieldValueInput(field_key=field.field_key, value="one")]))

    first = csv_backup_service.csv_backup_service.create_backup(db, str(folder), trigger_type="manual")
    first_path = folder / first.filename
    first_content = first_path.read_text(encoding="utf-8")
    second = csv_backup_service.csv_backup_service.create_backup(db, str(folder), trigger_type="manual")

    assert folder.is_dir()
    assert first.filename != second.filename
    assert first_path.read_text(encoding="utf-8") == first_content
    assert (folder / second.filename).is_file()


def test_settings_api_updates_and_manual_backup(db: Session, client: TestClient, tmp_path):
    get_response = client.get("/settings/csv-backup")
    assert get_response.status_code == 200
    assert get_response.json()["backup_frequency"] == "never"

    put_response = client.put(
        "/settings/csv-backup",
        json={"backup_directory": str(tmp_path), "backup_frequency": "weekly"},
    )
    assert put_response.status_code == 200, put_response.text
    assert put_response.json()["backup_directory"] == str(tmp_path.resolve())
    assert put_response.json()["backup_frequency"] == "weekly"

    run_response = client.post("/settings/csv-backup/run")
    assert run_response.status_code == 200, run_response.text
    payload = run_response.json()
    assert payload["filename"].startswith("jhr_records_backup_")
    assert payload["settings"]["last_successful_backup_at"] is not None
    assert (tmp_path / payload["filename"]).is_file()
