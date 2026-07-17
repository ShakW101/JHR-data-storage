from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
import os
import threading
import time
from uuid import UUID

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.database.session import SessionLocal
from app.models.audit import MetadataChangeLog, RecordChangeLog
from app.models.records import Record, RecordValue
from app.schemas.records import BulkPermanentDeletionResult, PermanentDeletionResult
from app.services import pdf_storage_service

DELETED_RECORD_RETENTION_DAYS = 30
RETENTION_CLEANUP_INTERVAL_SECONDS = 24 * 60 * 60


@dataclass(frozen=True)
class DeletedRecordExpiry:
    expires_at: datetime
    days_remaining: int
    is_expired: bool


class PermanentRecordDeletionError(ValueError):
    def __init__(self, message: str, *, code: str = "permanent_delete_failed") -> None:
        self.code = code
        super().__init__(message)


class PermanentRecordDeletionService:
    def delete_one(
        self,
        db: Session,
        record_id: UUID,
        *,
        source: str = "manual_single",
        require_soft_deleted: bool = True,
    ) -> PermanentDeletionResult:
        record = db.get(Record, record_id)
        if record is None:
            raise PermanentRecordDeletionError("Record not found.", code="record_not_found")
        if require_soft_deleted and not record.is_deleted:
            raise PermanentRecordDeletionError(
                "Only deleted records can be permanently deleted.",
                code="record_not_deleted",
            )
        return self._delete_record(db, record, source=source)

    def delete_all_deleted(self, db: Session, *, source: str = "manual_delete_all") -> BulkPermanentDeletionResult:
        ids = list(db.scalars(select(Record.id).where(Record.is_deleted.is_(True)).order_by(Record.record_identifier)).all())
        return self.delete_many(db, ids, source=source)

    def delete_many(self, db: Session, record_ids: list[UUID], *, source: str) -> BulkPermanentDeletionResult:
        requested = len(record_ids)
        deleted = 0
        failures: list[dict[str, str]] = []
        for record_id in record_ids:
            try:
                self.delete_one(db, record_id, source=source, require_soft_deleted=True)
                deleted += 1
            except PermanentRecordDeletionError as exc:
                db.rollback()
                failures.append({"record_id": str(record_id), "error_code": exc.code, "message": str(exc)})
            except Exception:
                db.rollback()
                failures.append({"record_id": str(record_id), "error_code": "unexpected_error", "message": "The record could not be permanently deleted."})
        return BulkPermanentDeletionResult(
            requested_count=requested,
            deleted_count=deleted,
            failed_count=len(failures),
            failures=failures,
        )

    def _delete_record(self, db: Session, record: Record, *, source: str) -> PermanentDeletionResult:
        identifier = record.record_identifier
        deleted_at = record.deleted_at
        pdf_deleted = self._delete_managed_pdf_if_present(db, record)
        db.execute(delete(RecordValue).where(RecordValue.record_id == record.id))
        db.execute(delete(RecordChangeLog).where(RecordChangeLog.record_id == record.id))
        db.add(
            MetadataChangeLog(
                entity_type="record",
                entity_id=record.id,
                entity_key=identifier,
                action="record_permanently_deleted",
                new_value_json={
                    "record_identifier": identifier,
                    "deletion_source": source,
                    "deleted_at": deleted_at.isoformat() if deleted_at else None,
                    "permanent_deleted_at": datetime.now(UTC).isoformat(),
                    "pdf_deleted": pdf_deleted,
                },
                change_source=source,
            )
        )
        db.delete(record)
        db.commit()
        return PermanentDeletionResult(record_identifier=identifier, pdf_deleted=pdf_deleted)

    def _delete_managed_pdf_if_present(self, db: Session, record: Record) -> bool:
        if not record.pdf_filename:
            return False
        try:
            root = pdf_storage_service.ensure_storage_root(db)
            path = pdf_storage_service.managed_path(record, root)
        except pdf_storage_service.PdfStorageError as exc:
            raise PermanentRecordDeletionError("The managed PDF path could not be verified.", code=exc.code) from exc
        if path.exists():
            try:
                path.unlink()
                return True
            except OSError as exc:
                raise PermanentRecordDeletionError("The managed PDF could not be deleted.", code="pdf_delete_failed") from exc
        return False


class DeletedRecordRetentionService:
    def __init__(self, permanent_deletion: PermanentRecordDeletionService | None = None) -> None:
        self.permanent_deletion = permanent_deletion or permanent_record_deletion_service

    def get_expiry_status(self, deleted_at: datetime) -> DeletedRecordExpiry:
        if deleted_at.tzinfo is None:
            deleted_at = deleted_at.replace(tzinfo=UTC)
        expires_at = deleted_at + timedelta(days=DELETED_RECORD_RETENTION_DAYS)
        now = datetime.now(UTC)
        remaining = expires_at - now
        days_remaining = max(0, remaining.days + (1 if remaining.total_seconds() % 86400 > 0 else 0))
        return DeletedRecordExpiry(
            expires_at=expires_at,
            days_remaining=days_remaining,
            is_expired=expires_at <= now,
        )

    def purge_expired_records(self, db: Session) -> BulkPermanentDeletionResult:
        cutoff = datetime.now(UTC) - timedelta(days=DELETED_RECORD_RETENTION_DAYS)
        ids = list(
            db.scalars(
                select(Record.id)
                .where(Record.is_deleted.is_(True), Record.deleted_at.is_not(None), Record.deleted_at <= cutoff)
                .order_by(Record.deleted_at, Record.record_identifier)
            ).all()
        )
        result = self.permanent_deletion.delete_many(db, ids, source="automatic_retention")
        db.add(
            MetadataChangeLog(
                entity_type="record_retention",
                entity_id=None,
                entity_key="deleted_records",
                action="deleted_record_retention_cleanup_run",
                new_value_json={
                    "retention_days": DELETED_RECORD_RETENTION_DAYS,
                    "expired_count": len(ids),
                    "deleted_count": result.deleted_count,
                    "failed_count": result.failed_count,
                },
                change_source="automatic_retention",
            )
        )
        db.commit()
        return result


def start_deleted_record_retention_worker() -> None:
    if os.environ.get("JHR_DISABLE_RETENTION_WORKER") == "1":
        return

    def run() -> None:
        while True:
            time.sleep(RETENTION_CLEANUP_INTERVAL_SECONDS)
            with SessionLocal() as db:
                deleted_record_retention_service.purge_expired_records(db)

    thread = threading.Thread(target=run, name="deleted-record-retention", daemon=True)
    thread.start()


def purge_expired_records_on_startup() -> None:
    with SessionLocal() as db:
        deleted_record_retention_service.purge_expired_records(db)


permanent_record_deletion_service = PermanentRecordDeletionService()
deleted_record_retention_service = DeletedRecordRetentionService(permanent_record_deletion_service)
