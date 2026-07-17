from __future__ import annotations

import tempfile
import threading
import time
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database.session import SessionLocal
from app.import_export.csv_service import export_records_csv
from app.models.metadata import FieldDefinition
from app.models.records import Record
from app.models.settings import AppSetting
from app.services.metadata_service import write_metadata_log

BACKUP_DIRECTORY_KEY = "backup_directory"
BACKUP_FREQUENCY_KEY = "backup_frequency"
LAST_SUCCESSFUL_BACKUP_AT_KEY = "last_successful_backup_at"
DEFAULT_BACKUP_DIRECTORY = r"D:\Lepto Research Backups"
DEFAULT_BACKUP_FREQUENCY = "never"
BACKUP_INTERVAL_SECONDS = 6 * 60 * 60
FREQUENCY_LABELS = {
    "never": "Never",
    "daily": "Daily",
    "every_3_days": "Every 3 days",
    "weekly": "Weekly",
    "monthly": "Monthly",
}
FREQUENCY_INTERVALS = {
    "daily": timedelta(days=1),
    "every_3_days": timedelta(days=3),
    "weekly": timedelta(days=7),
    "monthly": timedelta(days=30),
}


class CsvBackupError(ValueError):
    def __init__(self, message: str, *, code: str = "csv_backup_error") -> None:
        self.code = code
        super().__init__(message)


@dataclass(frozen=True)
class CsvBackupSettings:
    backup_directory: str
    backup_frequency: str
    last_successful_backup_at: datetime | None


@dataclass(frozen=True)
class CsvBackupResult:
    filename: str
    path: str
    destination_folder: str
    created_at: datetime
    record_count: int
    field_count: int
    trigger_type: str


class CsvBackupService:
    def get_settings(self, db: Session) -> CsvBackupSettings:
        return CsvBackupSettings(
            backup_directory=_setting_value(db, BACKUP_DIRECTORY_KEY, DEFAULT_BACKUP_DIRECTORY),
            backup_frequency=_normalize_frequency(_setting_value(db, BACKUP_FREQUENCY_KEY, DEFAULT_BACKUP_FREQUENCY)),
            last_successful_backup_at=_parse_optional_datetime(
                _setting_value(db, LAST_SUCCESSFUL_BACKUP_AT_KEY, "")
            ),
        )

    def update_settings(
        self,
        db: Session,
        *,
        backup_directory: str | None = None,
        backup_frequency: str | None = None,
    ) -> CsvBackupSettings:
        old = self.get_settings(db)
        changed: dict[str, object] = {}
        if backup_directory is not None:
            normalized = str(_normalize_directory(backup_directory))
            _upsert_setting(db, BACKUP_DIRECTORY_KEY, normalized)
            changed["backup_directory"] = normalized
        if backup_frequency is not None:
            frequency = _normalize_frequency(backup_frequency)
            _upsert_setting(db, BACKUP_FREQUENCY_KEY, frequency)
            changed["backup_frequency"] = frequency
        if changed:
            write_metadata_log(
                db,
                entity_type="app_setting",
                entity_id=None,
                entity_key="csv_backup",
                action="csv_backup_settings_changed",
                old_value={
                    "backup_directory": old.backup_directory,
                    "backup_frequency": old.backup_frequency,
                },
                new_value=changed,
            )
            db.commit()
        return self.get_settings(db)

    def create_backup(self, db: Session, destination_folder: str, *, trigger_type: str) -> CsvBackupResult:
        folder = _ensure_writable_directory(destination_folder)
        created_at = datetime.now(UTC)
        filename = _unique_backup_filename(folder, created_at)
        destination = (folder / filename).resolve()
        csv_content = export_records_csv(
            db,
            include_deleted=False,
            field_headers="display_name",
            active_fields_only=True,
            pdf_filename_header="PDF Filename",
            include_pdf_status=False,
        )
        tmp_path: Path | None = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                newline="",
                prefix=f".{filename}.",
                suffix=".tmp",
                dir=folder,
                delete=False,
            ) as handle:
                tmp_path = Path(handle.name)
                handle.write(csv_content)
            if destination.exists():
                filename = _unique_backup_filename(folder, datetime.now(UTC))
                destination = (folder / filename).resolve()
            tmp_path.replace(destination)
        except OSError as exc:
            if tmp_path:
                tmp_path.unlink(missing_ok=True)
            raise CsvBackupError("The CSV backup could not be written to the configured folder.", code="backup_write_failed") from exc
        return CsvBackupResult(
            filename=filename,
            path=str(destination),
            destination_folder=str(folder),
            created_at=created_at,
            record_count=_active_record_count(db),
            field_count=_active_field_count(db),
            trigger_type=trigger_type,
        )

    def test_directory(self, destination_folder: str) -> tuple[str, bool, str, str | None]:
        try:
            folder = _ensure_writable_directory(destination_folder)
        except CsvBackupError as exc:
            return "error", False, str(exc), None
        return "ok", True, "CSV backup location is ready.", str(folder)

    def create_manual_backup(self, db: Session) -> CsvBackupResult:
        settings = self.get_settings(db)
        self._audit(db, "manual_backup_started", trigger_type="manual", destination_folder=settings.backup_directory)
        db.commit()
        try:
            result = self.create_backup(db, settings.backup_directory, trigger_type="manual")
        except CsvBackupError as exc:
            self._audit(
                db,
                "manual_backup_failed",
                trigger_type="manual",
                destination_folder=settings.backup_directory,
                error_code=exc.code,
                message=str(exc),
            )
            db.commit()
            raise
        self._mark_success(db, result)
        self._audit_result(db, "manual_backup_completed", result)
        db.commit()
        return result

    def run_if_due(self, db: Session) -> CsvBackupResult | None:
        settings = self.get_settings(db)
        if not self.is_due(settings):
            return None
        try:
            result = self.create_backup(db, settings.backup_directory, trigger_type="automatic")
        except CsvBackupError as exc:
            self._audit(
                db,
                "automatic_backup_failed",
                trigger_type="automatic",
                destination_folder=settings.backup_directory,
                error_code=exc.code,
                message=str(exc),
            )
            db.commit()
            return None
        self._mark_success(db, result)
        self._audit_result(db, "automatic_backup_completed", result)
        db.commit()
        return result

    def is_due(self, settings: CsvBackupSettings, *, now: datetime | None = None) -> bool:
        if settings.backup_frequency == "never":
            return False
        interval = FREQUENCY_INTERVALS[settings.backup_frequency]
        if settings.last_successful_backup_at is None:
            return True
        now = now or datetime.now(UTC)
        last = settings.last_successful_backup_at
        if last.tzinfo is None:
            last = last.replace(tzinfo=UTC)
        return now - last >= interval

    def _mark_success(self, db: Session, result: CsvBackupResult) -> None:
        _upsert_setting(db, LAST_SUCCESSFUL_BACKUP_AT_KEY, result.created_at.isoformat())

    def _audit_result(self, db: Session, action: str, result: CsvBackupResult) -> None:
        self._audit(
            db,
            action,
            trigger_type=result.trigger_type,
            filename=result.filename,
            destination_folder=result.destination_folder,
            record_count=result.record_count,
            field_count=result.field_count,
            timestamp=result.created_at.isoformat(),
        )

    def _audit(self, db: Session, action: str, **metadata: object) -> None:
        write_metadata_log(
            db,
            entity_type="csv_backup",
            entity_id=None,
            entity_key="csv_backup",
            action=action,
            new_value={key: value for key, value in metadata.items() if value is not None},
        )


def _setting_value(db: Session, key: str, default: str) -> str:
    setting = db.get(AppSetting, key)
    return setting.setting_value if setting else default


def _upsert_setting(db: Session, key: str, value: str) -> AppSetting:
    setting = db.get(AppSetting, key)
    if setting is None:
        setting = AppSetting(setting_key=key, setting_value=value)
        db.add(setting)
    else:
        setting.setting_value = value
    return setting


def _normalize_frequency(value: str) -> str:
    frequency = value.strip()
    if frequency not in FREQUENCY_LABELS:
        raise CsvBackupError("Choose a valid backup frequency.", code="invalid_backup_frequency")
    return frequency


def _parse_optional_datetime(value: str) -> datetime | None:
    if not value.strip():
        return None
    parsed = datetime.fromisoformat(value)
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def _normalize_directory(raw: str) -> Path:
    value = raw.strip().strip('"')
    if not value:
        raise CsvBackupError("Backup location is required.", code="empty_backup_directory")
    return Path(value).expanduser().resolve()


def _ensure_writable_directory(raw: str) -> Path:
    path = _normalize_directory(raw)
    try:
        path.mkdir(parents=True, exist_ok=True)
        if not path.is_dir():
            raise CsvBackupError("The backup location is not a folder.", code="backup_path_not_directory")
        with tempfile.NamedTemporaryFile(prefix=".jhr-backup-test-", suffix=".tmp", dir=path, delete=False) as handle:
            test_path = Path(handle.name)
            handle.write(b"test")
        test_path.unlink(missing_ok=True)
    except CsvBackupError:
        raise
    except OSError as exc:
        raise CsvBackupError("The backup location is not writable.", code="backup_directory_not_writable") from exc
    return path


def _unique_backup_filename(folder: Path, created_at: datetime) -> str:
    base = f"jhr_records_backup_{created_at.astimezone().strftime('%Y-%m-%d_%H-%M-%S')}"
    filename = f"{base}.csv"
    suffix = 2
    while (folder / filename).exists():
        filename = f"{base}_{suffix}.csv"
        suffix += 1
    return filename


def _active_record_count(db: Session) -> int:
    return db.scalar(select(func.count()).select_from(Record).where(Record.is_deleted.is_(False))) or 0


def _active_field_count(db: Session) -> int:
    return db.scalar(select(func.count()).select_from(FieldDefinition).where(FieldDefinition.is_active.is_(True))) or 0


def start_csv_backup_worker() -> None:
    import os

    if os.environ.get("JHR_DISABLE_CSV_BACKUP_WORKER") == "1":
        return

    def run() -> None:
        while True:
            time.sleep(BACKUP_INTERVAL_SECONDS)
            with SessionLocal() as db:
                csv_backup_service.run_if_due(db)

    thread = threading.Thread(target=run, name="csv-backup", daemon=True)
    thread.start()


def run_csv_backup_if_due_on_startup() -> None:
    with SessionLocal() as db:
        csv_backup_service.run_if_due(db)


csv_backup_service = CsvBackupService()
