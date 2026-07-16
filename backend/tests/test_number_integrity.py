import csv
from decimal import Decimal
from io import StringIO
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.session import engine, get_db
from app.import_export.csv_service import export_records_csv
from app.main import app
from app.models.metadata import FieldDefinition, FieldGroup, FieldType
from app.models.records import RecordValue
from app.schemas.metadata import FieldDefinitionCreate
from app.schemas.records import FieldValueInput, RecordCreate
from app.services import metadata_service, record_service
from app.utils.numbers import format_decimal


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


def create_number_field(db: Session, *, decimal_places: int | None = None) -> FieldDefinition:
    suffix = uuid4().hex[:8]
    return metadata_service.create_field_definition(
        db,
            FieldDefinitionCreate(
                field_key=f"number_regression_{suffix}",
                display_name=f"Number Regression {suffix}",
                description=f"Numeric regression field {suffix} used to verify decimal-safe storage.",
                field_type_id=type_id(db, "number"),
            field_group_id=group_id(db),
            is_active=True,
            minimum_value=Decimal("-10000"),
            maximum_value=Decimal("10000"),
            decimal_places=decimal_places,
        ),
    )


def stored_number(db: Session, record_id: str, field: FieldDefinition) -> Decimal:
    value = db.scalar(
        select(RecordValue.number_value).where(
            RecordValue.record_id == UUID(record_id),
            RecordValue.field_definition_id == field.id,
        )
    )
    assert value is not None
    return value


@pytest.mark.parametrize(
    ("raw", "display"),
    [
        ("30", "30"),
        ("40", "40"),
        ("50", "50"),
        ("100", "100"),
        ("120", "120"),
        ("1000", "1000"),
        ("30.0", "30"),
        ("30.00", "30"),
        ("30.5", "30.5"),
        ("30.50", "30.5"),
        ("30.05", "30.05"),
        ("0", "0"),
        ("0.0", "0"),
        ("0.00", "0"),
        ("0.5", "0.5"),
        ("0.50", "0.5"),
        ("0.05", "0.05"),
        ("100.10", "100.1"),
        ("100.01", "100.01"),
        ("-30", "-30"),
        ("-40", "-40"),
        ("-30.50", "-30.5"),
    ],
)
def test_number_api_persistence_and_serialization_never_strips_integer_zeros(
    db: Session, client: TestClient, raw: str, display: str
):
    field = create_number_field(db)

    response = client.post("/records", json={"values": [{"field_key": field.field_key, "value": raw}]})

    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["values"][field.field_key] == display
    assert stored_number(db, payload["id"], field) == Decimal(raw)


def test_number_update_audit_and_csv_export_preserve_magnitude(db: Session, client: TestClient):
    field = create_number_field(db)
    created = client.post("/records", json={"values": [{"field_key": field.field_key, "value": "30"}]})
    assert created.status_code == 200, created.text
    record = created.json()
    assert stored_number(db, record["id"], field) == Decimal("30")

    updated = client.patch(
        f"/records/{record['id']}",
        json={"version": record["version"], "values": [{"field_key": field.field_key, "value": "40"}]},
    )

    assert updated.status_code == 200, updated.text
    assert updated.json()["values"][field.field_key] == "40"
    assert stored_number(db, record["id"], field) == Decimal("40")

    audit = record_service.list_audit(db, UUID(record["id"]))
    value_update = next(item for item in audit if item.action == "value_updated")
    assert value_update.old_value_json == {"value": "30"}
    assert value_update.new_value_json == {"value": "40"}

    exported = export_records_csv(db)
    rows = list(csv.DictReader(StringIO(exported)))
    exported_row = next(row for row in rows if row["Record Identifier"] == record["record_identifier"])
    assert exported_row[field.field_key] == "40"


def test_number_decimal_places_validation_does_not_change_magnitude(db: Session):
    field = create_number_field(db, decimal_places=2)
    record = record_service.create_record(
        db,
        RecordCreate(values=[FieldValueInput(field_key=field.field_key, value="30.05")]),
    )
    assert stored_number(db, str(record.id), field) == Decimal("30.05")


def test_number_formatter_only_strips_fractional_trailing_zeros():
    cases = {
        Decimal("30"): "30",
        Decimal("40"): "40",
        Decimal("100"): "100",
        Decimal("120"): "120",
        Decimal("30.00"): "30",
        Decimal("30.50"): "30.5",
        Decimal("30.05"): "30.05",
        Decimal("0.50"): "0.5",
        Decimal("0.05"): "0.05",
        Decimal("100.10"): "100.1",
        Decimal("100.01"): "100.01",
        Decimal("-30.50"): "-30.5",
    }
    for value, expected in cases.items():
        assert format_decimal(value) == expected
