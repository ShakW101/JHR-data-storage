from io import BytesIO

import pytest
from fastapi import UploadFile
from sqlalchemy.orm import Session

from app.database.session import engine
from app.models.audit import RecordChangeLog
from app.models.settings import AppSetting
from app.schemas.records import RecordCreate
from app.services import pdf_storage_service, record_service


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


def pdf_file(name: str = "source.pdf", body: bytes = b"%PDF-1.7\nbody") -> UploadFile:
    return UploadFile(file=BytesIO(body), filename=name, headers={"content-type": "application/pdf"})


def set_storage(db: Session, tmp_path):
    setting = db.get(AppSetting, pdf_storage_service.PDF_STORAGE_KEY)
    if setting is None:
        setting = AppSetting(setting_key=pdf_storage_service.PDF_STORAGE_KEY, setting_value=str(tmp_path))
        db.add(setting)
    else:
        setting.setting_value = str(tmp_path)
    db.flush()


def test_storage_directory_validation_creates_and_tests_directory(tmp_path):
    target = tmp_path / "pdfs"
    result = pdf_storage_service.validate_storage_directory(str(target))
    assert result.status == "ok"
    assert target.is_dir()


def test_valid_pdf_storage_persists_managed_metadata_and_checksum(db: Session, tmp_path):
    set_storage(db, tmp_path)
    record = record_service.create_record(db, RecordCreate())

    stored = pdf_storage_service.store_pdf(db, record.id, pdf_file("article.pdf"))

    assert stored.pdf_filename == f"{record.record_identifier}.pdf"
    assert stored.pdf_original_filename == "article.pdf"
    assert stored.pdf_checksum_sha256
    assert stored.pdf_file_size_bytes == len(b"%PDF-1.7\nbody")
    assert (tmp_path / stored.pdf_filename).is_file()
    assert stored.pdf_path == str((tmp_path / stored.pdf_filename).resolve())
    assert pdf_storage_service.pdf_status(stored, root=tmp_path).status == "available"


def test_invalid_pdf_signature_is_rejected_and_temp_file_cleaned(db: Session, tmp_path):
    set_storage(db, tmp_path)
    record = record_service.create_record(db, RecordCreate())

    with pytest.raises(pdf_storage_service.PdfStorageError) as exc:
        pdf_storage_service.store_pdf(db, record.id, pdf_file("bad.pdf", b"not a pdf"))

    assert exc.value.code == "invalid_pdf_signature"
    assert list(tmp_path.iterdir()) == []


def test_replacement_preserves_previous_pdf_when_new_file_is_invalid(db: Session, tmp_path):
    set_storage(db, tmp_path)
    record = record_service.create_record(db, RecordCreate())
    first = pdf_storage_service.store_pdf(db, record.id, pdf_file("first.pdf", b"%PDF-1.7\nfirst"))
    existing_path = tmp_path / first.pdf_filename
    old_content = existing_path.read_bytes()

    with pytest.raises(pdf_storage_service.PdfStorageError):
        pdf_storage_service.store_pdf(db, record.id, pdf_file("second.pdf", b"invalid"))

    assert existing_path.read_bytes() == old_content


def test_remove_pdf_deletes_managed_copy_and_audits(db: Session, tmp_path):
    set_storage(db, tmp_path)
    record = record_service.create_record(db, RecordCreate())
    stored = pdf_storage_service.store_pdf(db, record.id, pdf_file())
    path = tmp_path / stored.pdf_filename

    removed = pdf_storage_service.remove_pdf(db, record.id)

    assert not path.exists()
    assert removed.pdf_filename is None
    assert removed.pdf_status == "not_selected"
    actions = {row.action for row in db.query(RecordChangeLog).filter(RecordChangeLog.record_id == record.id).all()}
    assert {"pdf_stored", "pdf_removed"} <= actions


def test_content_path_detects_missing_managed_pdf(db: Session, tmp_path):
    set_storage(db, tmp_path)
    record = record_service.create_record(db, RecordCreate())
    stored = pdf_storage_service.store_pdf(db, record.id, pdf_file())
    (tmp_path / stored.pdf_filename).unlink()

    with pytest.raises(pdf_storage_service.PdfStorageError) as exc:
        pdf_storage_service.content_path(db, record.id)

    assert exc.value.code == "pdf_missing"
