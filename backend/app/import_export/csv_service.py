from io import StringIO
from pathlib import Path
from typing import Any

import pandas as pd
from sqlalchemy.orm import Session

from app.services import record_service


def preview_csv(path: Path, limit: int = 20) -> dict[str, Any]:
    df = pd.read_csv(path, dtype=str, keep_default_na=False, nrows=limit)
    return {"headers": list(df.columns), "rows": df.fillna("").to_dict(orient="records")}


def export_records_csv(db: Session, *, include_deleted: bool = False) -> str:
    page = record_service.list_records(db, page=1, page_size=10000, include_deleted=include_deleted)
    rows = []
    for item in page.items:
        row = {
            "Record Identifier": item.record_identifier,
            "Stored PDF": item.pdf_status.managed_filename or "",
            "PDF Status": item.pdf_status.status,
        }
        row.update(item.values)
        rows.append(row)
    output = StringIO()
    pd.DataFrame(rows).to_csv(output, index=False, encoding="utf-8")
    return output.getvalue()
