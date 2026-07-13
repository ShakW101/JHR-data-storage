from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.validation.engine import MetadataValidator, ValidationFailure


def field(key, storage, **kwargs):
    return SimpleNamespace(
        id=uuid4(),
        field_key=key,
        display_name=kwargs.get("display_name", key.title()),
        is_active=kwargs.get("is_active", True),
        is_required=kwargs.get("is_required", False),
        allow_null=kwargs.get("allow_null", True),
        minimum_value=kwargs.get("minimum_value"),
        maximum_value=kwargs.get("maximum_value"),
        decimal_places=kwargs.get("decimal_places"),
        field_type=SimpleNamespace(storage_kind=storage),
        options=kwargs.get("options", []),
    )


def option(value, active=True, owner=None):
    return SimpleNamespace(
        id=uuid4(),
        option_value=value,
        display_label=value,
        is_active=active,
        field_definition_id=owner,
    )


class StubValidator(MetadataValidator):
    def __init__(self, fields):
        self._fields = {item.field_key: item for item in fields}
        self.db = None

    def load_fields(self):
        return self._fields


def test_integer_validation_accepts_whole_numbers():
    age = field("age", "integer", minimum_value=0, maximum_value=130)
    result = StubValidator([age]).validate_payload({"age": "42"}, require_required_fields=False)
    assert result[0].value == 42


def test_integer_validation_rejects_decimal():
    age = field("age", "integer")
    with pytest.raises(ValidationFailure) as exc:
        StubValidator([age]).validate_payload({"age": "42.5"}, require_required_fields=False)
    assert exc.value.errors[0].error_code == "invalid_integer"


def test_decimal_precision_and_range_validation():
    stay = field("stay", "decimal", minimum_value=Decimal("0"), maximum_value=Decimal("90"), decimal_places=1)
    with pytest.raises(ValidationFailure) as exc:
        StubValidator([stay]).validate_payload({"stay": "91.25"}, require_required_fields=False)
    codes = {error.error_code for error in exc.value.errors}
    assert {"maximum_value", "decimal_places"} <= codes


def test_required_field_validation():
    country = field("country", "single_option", is_required=True)
    with pytest.raises(ValidationFailure) as exc:
        StubValidator([country]).validate_payload({}, require_required_fields=True)
    assert exc.value.errors[0].error_code == "required"


def test_category_option_must_be_configured_and_active():
    sex = field("sex", "single_option", options=[option("M"), option("F", active=False)])
    ok = StubValidator([sex]).validate_payload({"sex": "M"}, require_required_fields=False)
    assert ok[0].value == "M"
    with pytest.raises(ValidationFailure) as inactive:
        StubValidator([sex]).validate_payload({"sex": "F"}, require_required_fields=False)
    assert inactive.value.errors[0].error_code == "inactive_option"
    with pytest.raises(ValidationFailure) as invalid:
        StubValidator([sex]).validate_payload({"sex": "X"}, require_required_fields=False)
    assert invalid.value.errors[0].error_code == "invalid_option"


def test_null_nm_no_are_distinct():
    marker = field("marker", "single_option", options=[option("NM"), option("No")])
    result = StubValidator([marker]).validate_payload({"marker": "NM"}, require_required_fields=False)
    blank = StubValidator([marker]).validate_payload({"marker": ""}, require_required_fields=False)
    no = StubValidator([marker]).validate_payload({"marker": "No"}, require_required_fields=False)
    assert result[0].value == "NM"
    assert blank[0].is_clear is True
    assert no[0].value == "No"
