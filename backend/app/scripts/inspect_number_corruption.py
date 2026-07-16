from __future__ import annotations

from collections import Counter
from decimal import Decimal

from sqlalchemy import func, select

from app.database.session import SessionLocal
from app.models.audit import RecordChangeLog
from app.models.metadata import FieldDefinition, FieldType
from app.models.records import Record, RecordValue
from app.utils.numbers import format_decimal

SUSPICIOUS_VALUES = {Decimal("1"), Decimal("2"), Decimal("3"), Decimal("4"), Decimal("5"), Decimal("12")}


def main() -> None:
    with SessionLocal() as db:
        fields = list(
            db.scalars(
                select(FieldDefinition)
                .join(FieldType, FieldType.id == FieldDefinition.field_type_id)
                .where(FieldType.storage_kind == "number")
                .order_by(FieldDefinition.field_key)
            ).all()
        )
        print("Read-only Number corruption inspection")
        print("No data was modified.")
        print(f"Number fields: {len(fields)}")
        for field in fields:
            rows = list(
                db.execute(
                    select(Record.record_identifier, RecordValue.number_value)
                    .join(RecordValue, RecordValue.record_id == Record.id)
                    .where(RecordValue.field_definition_id == field.id, RecordValue.number_value.is_not(None))
                    .order_by(Record.record_identifier)
                )
            )
            values = [value for _identifier, value in rows if value is not None]
            suspicious = [(identifier, value) for identifier, value in rows if value in SUSPICIOUS_VALUES]
            print()
            print(f"{field.field_key} ({field.display_name})")
            print(f"  values: {len(values)}")
            if values:
                print(f"  min/max: {format_decimal(min(values))} / {format_decimal(max(values))}")
                common = Counter(format_decimal(value) for value in values).most_common(8)
                print(f"  most common: {', '.join(f'{value} ({count})' for value, count in common)}")
            if suspicious:
                preview = ", ".join(f"{identifier}={format_decimal(value)}" for identifier, value in suspicious[:10])
                print(f"  suspicious small values: {len(suspicious)}; examples: {preview}")

        audit_count = db.scalar(
            select(func.count())
            .select_from(RecordChangeLog)
            .join(FieldDefinition, FieldDefinition.id == RecordChangeLog.field_definition_id)
            .join(FieldType, FieldType.id == FieldDefinition.field_type_id)
            .where(FieldType.storage_kind == "number")
        )
        print()
        print(f"Number-field audit rows: {audit_count or 0}")
        recent_audit = list(
            db.execute(
                select(
                    Record.record_identifier,
                    FieldDefinition.field_key,
                    RecordChangeLog.action,
                    RecordChangeLog.old_value_json,
                    RecordChangeLog.new_value_json,
                    RecordChangeLog.changed_at,
                )
                .join(Record, Record.id == RecordChangeLog.record_id)
                .join(FieldDefinition, FieldDefinition.id == RecordChangeLog.field_definition_id)
                .join(FieldType, FieldType.id == FieldDefinition.field_type_id)
                .where(FieldType.storage_kind == "number")
                .order_by(RecordChangeLog.changed_at.desc())
                .limit(10)
            )
        )
        if recent_audit:
            print("Recent number-field audit rows:")
            for identifier, field_key, action, old_value, new_value, changed_at in recent_audit:
                print(
                    f"  {changed_at} {identifier} {field_key} {action}: "
                    f"old={old_value} new={new_value}"
                )
        print("Review suspicious values manually; this tool does not infer or repair corrupted data.")


if __name__ == "__main__":
    main()
