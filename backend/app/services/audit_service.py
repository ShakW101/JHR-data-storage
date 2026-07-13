from typing import Any
from uuid import UUID

from sqlalchemy.orm import Session

from app.models.audit import RecordChangeLog


def write_record_log(
    db: Session,
    *,
    record_id: UUID,
    action: str,
    field_definition_id: UUID | None = None,
    old_value: Any = None,
    new_value: Any = None,
    changed_by: str = "local_user",
    change_source: str = "app",
) -> RecordChangeLog:
    log = RecordChangeLog(
        record_id=record_id,
        field_definition_id=field_definition_id,
        action=action,
        old_value_json={"value": old_value} if old_value is not None else None,
        new_value_json={"value": new_value} if new_value is not None else None,
        changed_by=changed_by,
        change_source=change_source,
    )
    db.add(log)
    return log
