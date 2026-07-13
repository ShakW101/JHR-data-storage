from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.import_export.csv_service import export_records_csv

router = APIRouter(prefix="/csv", tags=["csv"])


@router.get("/export")
def export_csv(include_deleted: bool = False, db: Session = Depends(get_db)) -> Response:
    content = export_records_csv(db, include_deleted=include_deleted)
    return Response(
        content=content,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": "attachment; filename=jhr-records-export.csv"},
    )
