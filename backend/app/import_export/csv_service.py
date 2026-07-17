from io import StringIO
from pathlib import Path
from typing import Any

import pandas as pd
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.metadata import FieldDefinition
from app.models.records import Record
from app.services import record_service


def preview_csv(path: Path, limit: int = 20) -> dict[str, Any]:
    df = pd.read_csv(path, dtype=str, keep_default_na=False, nrows=limit)
    return {"headers": list(df.columns), "rows": df.fillna("").to_dict(orient="records")}


def export_records_csv(
    db: Session,
    *,
    include_deleted: bool = False,
    field_headers: str = "field_key",
    active_fields_only: bool = False,
    pdf_filename_header: str = "Stored PDF",
    include_pdf_status: bool = True,
) -> str:
    total = _record_count(db, include_deleted=include_deleted)
    page = record_service.list_records(db, page=1, page_size=max(total, 1), include_deleted=include_deleted)
    fields = _ordered_fields(db, active_only=active_fields_only)
    rows = []
    for item in page.items:
        row = {
            "Record Identifier": item.record_identifier,
            pdf_filename_header: item.pdf_status.managed_filename or "",
            "PDF Status": item.pdf_status.status,
        }
        if not include_pdf_status:
            row.pop("PDF Status")
        for field in fields:
            header = field.display_name if field_headers == "display_name" else field.field_key
            row[header] = item.values.get(field.field_key, "")
        rows.append(row)
    output = StringIO()
    pd.DataFrame(rows).to_csv(output, index=False, encoding="utf-8")
    return output.getvalue()


def _record_count(db: Session, *, include_deleted: bool) -> int:
    stmt = select(func.count()).select_from(Record)
    if not include_deleted:
        stmt = stmt.where(Record.is_deleted.is_(False))
    return db.scalar(stmt) or 0


def _ordered_fields(db: Session, *, active_only: bool) -> list[FieldDefinition]:
    fields = list(db.scalars(select(FieldDefinition)).all())
    if active_only:
        fields = [field for field in fields if field.is_active]
    return sorted(
        fields,
        key=lambda field: (
            field.field_group.display_order if field.field_group else 999999,
            field.display_order,
            field.display_name,
        ),
    )
