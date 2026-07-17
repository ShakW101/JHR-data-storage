import json
from decimal import Decimal
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.session import engine, get_db
from app.main import app
from app.models.metadata import FieldGroup, FieldType
from app.schemas.metadata import FieldDefinitionCreate, FieldDefinitionCreateWithOptions, FieldOptionCreate
from app.schemas.records import FieldValueInput, RecordCreate
from app.services import metadata_service, record_service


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


@pytest.fixture()
def client(db: Session) -> TestClient:
    def override_db():
        yield db

    app.dependency_overrides[get_db] = override_db
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()


def type_id(db: Session, key: str):
    value = db.scalar(select(FieldType.id).where(FieldType.type_key == key))
    assert value is not None
    return value


def group_id(db: Session):
    value = db.scalar(select(FieldGroup.id).where(FieldGroup.group_key == "general"))
    assert value is not None
    return value


def create_field(db: Session, type_key: str, name: str):
    suffix = uuid4().hex[:8]
    return metadata_service.create_field_definition(
        db,
        FieldDefinitionCreate(
            field_key=f"filter_{name}_{suffix}",
            display_name=f"Filter {name.title()} {suffix}",
            description=f"Research description for filter {name} {suffix}.",
            field_type_id=type_id(db, type_key),
            field_group_id=group_id(db),
            is_active=True,
            allow_null=True,
            minimum_value=Decimal("-10000") if type_key == "number" else None,
            maximum_value=Decimal("10000") if type_key == "number" else None,
        ),
    )


def option(value: str) -> FieldOptionCreate:
    return FieldOptionCreate(
        option_value=value,
        display_label=value,
        description=f"Research description for option {value}.",
        is_active=True,
    )


def create_category_field(db: Session):
    suffix = uuid4().hex[:8]
    return metadata_service.create_field_definition_with_options(
        db,
        FieldDefinitionCreateWithOptions(
            field=FieldDefinitionCreate(
                field_key=f"filter_category_{suffix}",
                display_name=f"Filter Category {suffix}",
                description=f"Research description for filter category {suffix}.",
                field_type_id=type_id(db, "category"),
                field_group_id=group_id(db),
                is_active=True,
                allow_null=True,
            ),
            options=[option("Male"), option("Female"), option("NM")],
        ),
    )


def create_record(identifier: str, values: list[FieldValueInput]):
    return RecordCreate(record_identifier=identifier, values=values)


def identifiers(payload: dict) -> list[str]:
    return [item["record_identifier"] for item in payload["items"]]


def test_metadata_filters_apply_and_across_fields_or_within_category(db: Session, client: TestClient):
    text = create_field(db, "text", "text")
    number = create_field(db, "number", "number")
    category = create_category_field(db)
    boolean = create_field(db, "boolean", "boolean")
    suffix = uuid4().hex[:8]
    records = [
        create_record(
            f"FILTER-{suffix}-001",
            [
                FieldValueInput(field_key=text.field_key, value="Severe leptospirosis"),
                FieldValueInput(field_key=number.field_key, value="30"),
                FieldValueInput(field_key=category.field_key, value="Male"),
                FieldValueInput(field_key=boolean.field_key, value=True),
            ],
        ),
        create_record(
            f"FILTER-{suffix}-002",
            [
                FieldValueInput(field_key=text.field_key, value="Mild leptospirosis"),
                FieldValueInput(field_key=number.field_key, value="40"),
                FieldValueInput(field_key=category.field_key, value="Female"),
                FieldValueInput(field_key=boolean.field_key, value=False),
            ],
        ),
        create_record(
            f"FILTER-{suffix}-003",
            [
                FieldValueInput(field_key=text.field_key, value="Unrelated condition"),
                FieldValueInput(field_key=number.field_key, value="120"),
                FieldValueInput(field_key=category.field_key, value="NM"),
                FieldValueInput(field_key=boolean.field_key, value=True),
            ],
        ),
        create_record(f"FILTER-{suffix}-004", []),
    ]
    for record in records:
        record_service.create_record(db, record)

    filters = [
        {"field_key": text.field_key, "field_type": "text", "operator": "contains", "value": "LEPTO"},
        {"field_key": number.field_key, "field_type": "number", "minimum": "30", "maximum": "40"},
        {"field_key": category.field_key, "field_type": "category", "values": ["Male", "Female"]},
    ]

    response = client.get("/records", params={"filters": json.dumps(filters), "page_size": 200})

    assert response.status_code == 200, response.text
    assert identifiers(response.json()) == [f"FILTER-{suffix}-001", f"FILTER-{suffix}-002"]

    boolean_response = client.get(
        "/records",
        params={
            "filters": json.dumps([{"field_key": boolean.field_key, "field_type": "boolean", "value": False}]),
            "page_size": 200,
        },
    )

    assert boolean_response.status_code == 200, boolean_response.text
    assert f"FILTER-{suffix}-002" in identifiers(boolean_response.json())
    assert f"FILTER-{suffix}-004" not in identifiers(boolean_response.json())


def test_record_filter_validation_rejects_unknown_date_and_invalid_category(db: Session, client: TestClient):
    date_field = create_field(db, "date", "date")
    category = create_category_field(db)

    unknown = client.get(
        "/records",
        params={"filters": json.dumps([{"field_key": "missing_filter_field", "field_type": "text", "value": "x"}])},
    )
    assert unknown.status_code == 422
    assert unknown.json()["detail"]["error_code"] == "INVALID_RECORD_FILTER"

    date_response = client.get(
        "/records",
        params={"filters": json.dumps([{"field_key": date_field.field_key, "field_type": "date", "value": "2026-01-01"}])},
    )
    assert date_response.status_code == 422
    assert "Date fields cannot be filtered" in date_response.json()["detail"]["message"]

    invalid_category = client.get(
        "/records",
        params={"filters": json.dumps([{"field_key": category.field_key, "field_type": "category", "values": ["Other"]}])},
    )
    assert invalid_category.status_code == 422
    assert "Invalid category option" in invalid_category.json()["detail"]["message"]
