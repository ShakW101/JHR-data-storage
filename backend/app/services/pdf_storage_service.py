from __future__ import annotations

import hashlib
import os
import re
import tempfile
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

from fastapi import UploadFile
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.records import Record
from app.models.settings import AppSetting
from app.schemas.records import PdfStatusRead
from app.schemas.settings import PdfStorageTestResult
from app.services.audit_service import write_record_log
from app.services.metadata_service import write_metadata_log

PDF_STORAGE_KEY = "pdf_storage_directory"
CHUNK_SIZE = 1024 * 1024
WINDOWS_RESERVED_NAMES = {
    "CON",
    "PRN",
    "AUX",
    "NUL",
    *(f"COM{index}" for index in range(1, 10)),
    *(f"LPT{index}" for index in range(1, 10)),
}


class PdfStorageError(ValueError):
    def __init__(self, message: str, *, code: str = "pdf_storage_error") -> None:
        self.code = code
        super().__init__(message)


@dataclass(frozen=True)
class StorageRoot:
    path: Path
    setting: AppSetting | None = None


def get_storage_directory(db: Session) -> StorageRoot:
    setting = db.get(AppSetting, PDF_STORAGE_KEY)
    raw = setting.setting_value if setting else get_settings().default_pdf_storage_directory
    return StorageRoot(path=normalize_directory(raw), setting=setting)


def normalize_directory(raw: str) -> Path:
    raw = raw.strip().strip('"')
    if not raw:
        raise PdfStorageError("PDF storage location is required.", code="empty_storage_directory")
    return Path(raw).expanduser().resolve()


def validate_storage_directory(raw: str, *, create: bool = True) -> PdfStorageTestResult:
    try:
        path = normalize_directory(raw)
        if create:
            path.mkdir(parents=True, exist_ok=True)
        if not path.exists():
            return PdfStorageTestResult(
                status="error",
                canonical_path=str(path),
                message="The PDF storage location does not exist.",
            )
        if not path.is_dir():
            return PdfStorageTestResult(
                status="error",
                canonical_path=str(path),
                message="The PDF storage location is not a folder.",
            )
        with tempfile.NamedTemporaryFile(prefix=".jhr-test-", suffix=".tmp", dir=path, delete=False) as handle:
            test_path = Path(handle.name)
            handle.write(b"test")
        test_path.unlink(missing_ok=True)
        return PdfStorageTestResult(
            status="ok",
            canonical_path=str(path),
            can_write=True,
            message="PDF storage location is ready.",
        )
    except Exception as exc:  # noqa: BLE001
        return PdfStorageTestResult(status="error", message=f"PDF storage location is not writable: {exc}")


def set_storage_directory(db: Session, raw: str) -> AppSetting:
    result = validate_storage_directory(raw, create=True)
    if result.status != "ok" or not result.canonical_path:
        raise PdfStorageError(result.message, code="invalid_storage_directory")
    current = get_storage_directory(db)
    proposed = Path(result.canonical_path).resolve()
    if current.path != proposed and managed_pdf_count(db) > 0:
        raise PdfStorageError(
            "The PDF storage location cannot be changed while stored PDFs exist. Move the stored PDFs using the storage migration tool first.",
            code="stored_pdfs_exist",
        )
    setting = db.get(AppSetting, PDF_STORAGE_KEY)
    old = setting.setting_value if setting else None
    if setting is None:
        setting = AppSetting(setting_key=PDF_STORAGE_KEY, setting_value=str(proposed))
        db.add(setting)
    else:
        setting.setting_value = str(proposed)
    write_metadata_log(
        db,
        entity_type="app_setting",
        entity_id=None,
        entity_key=PDF_STORAGE_KEY,
        action="pdf_storage_location_changed",
        old_value={"pdf_storage_directory": old} if old else None,
        new_value={"pdf_storage_directory": str(proposed)},
    )
    db.commit()
    db.refresh(setting)
    return setting


def managed_pdf_count(db: Session) -> int:
    return db.scalar(select(func.count()).select_from(Record).where(Record.pdf_filename.is_not(None))) or 0


def storage_status(db: Session):
    root = get_storage_directory(db)
    result = validate_storage_directory(str(root.path), create=True)
    return result, root


def pdf_status(record: Record, *, root: Path | None = None) -> PdfStatusRead:
    if not record.pdf_filename:
        return PdfStatusRead(status="not_selected")
    root = root or normalize_directory(record.pdf_path).parent if record.pdf_path else None
    exists = False
    status = record.pdf_status or "available"
    if record.pdf_path:
        try:
            path = Path(record.pdf_path).resolve()
            if root is None or is_inside(path, root):
                exists = path.is_file()
        except OSError:
            exists = False
    if not exists and status == "available":
        status = "missing"
    return PdfStatusRead(
        status=status,
        managed_filename=record.pdf_filename,
        original_filename=record.pdf_original_filename,
        stored_at=record.pdf_stored_at,
        file_size_bytes=record.pdf_file_size_bytes,
        checksum_sha256=record.pdf_checksum_sha256,
        exists=exists,
        can_open_in_system_reader=True,
    )


def sanitize_record_identifier(identifier: str) -> str:
    if any(part in identifier for part in ("/", "\\")) or ".." in identifier:
        raise PdfStorageError("Record identifier cannot be used as a PDF filename.", code="invalid_record_identifier")
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", identifier.strip()).strip(" .")
    if not name:
        raise PdfStorageError("Record identifier cannot be used as a PDF filename.", code="invalid_record_identifier")
    if name.upper() in WINDOWS_RESERVED_NAMES:
        name = f"{name}_record"
    return f"{name}.pdf"


def store_pdf(db: Session, record_id: UUID, file: UploadFile) -> Record:
    record = _get_record(db, record_id)
    if record.is_deleted:
        raise PdfStorageError("PDFs cannot be stored for deleted records.", code="record_deleted")
    root = ensure_storage_root(db)
    original = Path(file.filename or "").name
    if not original.lower().endswith(".pdf"):
        raise PdfStorageError("Choose a PDF file.", code="invalid_extension")
    content_type = (file.content_type or "").lower()
    if content_type and content_type not in {"application/pdf", "application/x-pdf", "application/octet-stream"}:
        raise PdfStorageError("The selected file does not appear to be a PDF.", code="invalid_mime_type")
    filename = sanitize_record_identifier(record.record_identifier)
    destination = safe_child(root, filename)
    tmp_path: Path | None = None
    backup_path: Path | None = None
    old_metadata = _metadata_snapshot(record)
    had_existing = destination.exists()
    try:
        with tempfile.NamedTemporaryFile(prefix=f".{filename}.", suffix=".tmp", dir=root, delete=False) as handle:
            tmp_path = Path(handle.name)
            digest = hashlib.sha256()
            size = 0
            saw_header = False
            while True:
                chunk = file.file.read(CHUNK_SIZE)
                if not chunk:
                    break
                if not saw_header:
                    saw_header = True
                    if not chunk.startswith(b"%PDF-"):
                        raise PdfStorageError("The selected file is not a valid PDF.", code="invalid_pdf_signature")
                size += len(chunk)
                if size > get_settings().max_pdf_size_bytes:
                    limit_mb = get_settings().max_pdf_size_bytes // (1024 * 1024)
                    raise PdfStorageError(
                        f"The selected PDF is larger than the allowed {limit_mb} MB limit.",
                        code="file_too_large",
                    )
                digest.update(chunk)
                handle.write(chunk)
        if not saw_header:
            raise PdfStorageError("Choose a PDF file.", code="empty_pdf")
        checksum = digest.hexdigest()
        if had_existing:
            backup_path = safe_child(root, f".{filename}.previous")
            os.replace(destination, backup_path)
        os.replace(tmp_path, destination)
        tmp_path = None
        _apply_metadata(record, destination, filename, original, size, checksum)
        action = "pdf_replaced" if old_metadata["pdf_filename"] else "pdf_stored"
        write_record_log(
            db,
            record_id=record.id,
            action=action,
            old_value=old_metadata if action == "pdf_replaced" else None,
            new_value={
                "managed_filename": filename,
                "original_filename": original,
                "file_size_bytes": size,
                "checksum_sha256": checksum,
            },
        )
        db.commit()
        if backup_path:
            backup_path.unlink(missing_ok=True)
        db.refresh(record)
        return record
    except Exception:
        if tmp_path:
            tmp_path.unlink(missing_ok=True)
        if backup_path and backup_path.exists() and not destination.exists():
            os.replace(backup_path, destination)
        _restore_metadata(record, old_metadata)
        db.rollback()
        raise
    finally:
        file.file.close()


def remove_pdf(db: Session, record_id: UUID) -> Record:
    record = _get_record(db, record_id)
    if not record.pdf_filename:
        return record
    root = ensure_storage_root(db)
    path = managed_path(record, root)
    old = _metadata_snapshot(record)
    if path.exists():
        path.unlink()
    elif record.pdf_status == "available":
        record.pdf_status = "missing"
        db.commit()
        raise PdfStorageError("The stored PDF could not be found. Choose the PDF again to restore it.", code="pdf_missing")
    _clear_metadata(record)
    write_record_log(db, record_id=record.id, action="pdf_removed", old_value=old)
    db.commit()
    db.refresh(record)
    return record


def content_path(db: Session, record_id: UUID) -> Path:
    record = _get_record(db, record_id)
    root = ensure_storage_root(db)
    path = managed_path(record, root)
    if not path.is_file():
        _mark_missing(db, record)
        raise PdfStorageError("The stored PDF could not be found. Choose the PDF again to restore it.", code="pdf_missing")
    return path


def open_system_reader(db: Session, record_id: UUID) -> None:
    path = content_path(db, record_id)
    if os.name == "nt":
        os.startfile(str(path))  # type: ignore[attr-defined]
    else:
        raise PdfStorageError("Opening PDFs in the system reader is only available on Windows.", code="unsupported_platform")


def ensure_storage_root(db: Session) -> Path:
    root = get_storage_directory(db).path
    result = validate_storage_directory(str(root), create=True)
    if result.status != "ok":
        raise PdfStorageError(result.message, code="storage_unavailable")
    return Path(result.canonical_path or root).resolve()


def managed_path(record: Record, root: Path) -> Path:
    if not record.pdf_filename:
        raise PdfStorageError("No stored PDF is associated with this record.", code="pdf_not_selected")
    return safe_child(root, record.pdf_filename)


def safe_child(root: Path, filename: str) -> Path:
    root = root.resolve()
    destination = (root / filename).resolve()
    if not is_inside(destination, root):
        raise PdfStorageError("Managed PDF path is outside the storage location.", code="path_escape")
    return destination


def is_inside(path: Path, root: Path) -> bool:
    try:
        path.resolve().relative_to(root.resolve())
        return True
    except ValueError:
        return False


def _get_record(db: Session, record_id: UUID) -> Record:
    record = db.get(Record, record_id)
    if record is None:
        raise PdfStorageError("Record not found.", code="record_not_found")
    return record


def _apply_metadata(record: Record, path: Path, filename: str, original: str, size: int, checksum: str) -> None:
    record.pdf_path = str(path)
    record.pdf_filename = filename
    record.pdf_original_filename = original or None
    record.pdf_stored_at = datetime.now(UTC)
    record.pdf_file_size_bytes = size
    record.pdf_checksum_sha256 = checksum
    record.pdf_status = "available"
    record.version += 1


def _clear_metadata(record: Record) -> None:
    record.pdf_path = None
    record.pdf_filename = None
    record.pdf_original_filename = None
    record.pdf_stored_at = None
    record.pdf_file_size_bytes = None
    record.pdf_checksum_sha256 = None
    record.pdf_status = "not_selected"
    record.version += 1


def _metadata_snapshot(record: Record) -> dict[str, object]:
    return {
        "pdf_path": record.pdf_path,
        "pdf_filename": record.pdf_filename,
        "pdf_original_filename": record.pdf_original_filename,
        "pdf_stored_at": record.pdf_stored_at.isoformat() if record.pdf_stored_at else None,
        "pdf_file_size_bytes": record.pdf_file_size_bytes,
        "pdf_checksum_sha256": record.pdf_checksum_sha256,
        "pdf_status": record.pdf_status,
    }


def _restore_metadata(record: Record, snapshot: dict[str, object]) -> None:
    record.pdf_path = snapshot["pdf_path"]  # type: ignore[assignment]
    record.pdf_filename = snapshot["pdf_filename"]  # type: ignore[assignment]
    record.pdf_original_filename = snapshot["pdf_original_filename"]  # type: ignore[assignment]
    record.pdf_file_size_bytes = snapshot["pdf_file_size_bytes"]  # type: ignore[assignment]
    record.pdf_checksum_sha256 = snapshot["pdf_checksum_sha256"]  # type: ignore[assignment]
    record.pdf_status = snapshot["pdf_status"] or "not_selected"  # type: ignore[assignment]
    stored_at = snapshot["pdf_stored_at"]
    record.pdf_stored_at = datetime.fromisoformat(stored_at) if isinstance(stored_at, str) else None


def _mark_missing(db: Session, record: Record) -> None:
    if record.pdf_status != "missing":
        record.pdf_status = "missing"
        write_record_log(db, record_id=record.id, action="pdf_missing_detected", old_value="available", new_value="missing")
        db.commit()
