import json

from sqlalchemy import text

from app.database.session import SessionLocal


def main() -> None:
    query = text(
        """
        select entity_key,
               old_value_json->>'display_name' as display_name,
               old_value_json->>'field_type' as old_type,
               new_value_json->>'field_type' as new_type,
               coalesce((new_value_json->>'value_count')::int, 0) as value_count,
               coalesce((new_value_json->>'conversion_success_count')::int, 0) as conversion_success_count,
               coalesce((new_value_json->>'conversion_failure_count')::int, 0) as conversion_failure_count,
               new_value_json->>'warning' as warning
        from metadata_change_log
        where action = 'field_type_migrated'
        order by changed_at, entity_key
        """
    )
    with SessionLocal() as db:
        rows = [dict(row._mapping) for row in db.execute(query).all()]
    print(json.dumps(rows, indent=2, default=str))


if __name__ == "__main__":
    main()
