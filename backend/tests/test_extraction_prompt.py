import json
import re
from uuid import uuid4

import pytest
from sqlalchemy import delete, select, text
from sqlalchemy.orm import Session

from app.ai.exceptions import ExtractionPromptMetadataIncomplete
from app.ai.extraction_prompt_builder import EXTRACTION_PROMPT_INTRODUCTION
from app.ai.extraction_prompt_cache import ExtractionPromptCache
from app.ai.extraction_prompt_service import ExtractionPromptService
from app.ai.metadata_revision import get_metadata_revision
from app.database.session import engine
from app.models.audit import MetadataChangeLog
from app.models.metadata import FieldGroup, FieldType
from app.models.settings import AIPromptSettings
from app.schemas.metadata import (
    FieldDefinitionCreate,
    FieldDefinitionCreateWithOptions,
    FieldDefinitionUpdate,
    FieldGroupCreate,
    FieldOptionCreate,
)
from app.schemas.records import RecordCreate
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


def type_id(db: Session, key: str):
    value = db.scalar(select(FieldType.id).where(FieldType.type_key == key))
    assert value is not None
    return value


def prompt_service() -> ExtractionPromptService:
    return ExtractionPromptService(cache=ExtractionPromptCache())


def group(db: Session, name: str, order: int) -> FieldGroup:
    suffix = uuid4().hex[:8]
    return metadata_service.create_field_group(
        db,
        FieldGroupCreate(
            group_key=f"prompt_{suffix}",
            display_name=name,
            description=f"{name} group description from test metadata.",
            display_order=order,
            is_active=True,
        ),
    )


def field_payload(db: Session, group_id, type_key: str, key: str, name: str, order: int):
    return FieldDefinitionCreate(
        field_key=key,
        display_name=name,
        description=f"{name} field description from test metadata.",
        field_type_id=type_id(db, type_key),
        field_group_id=group_id,
        display_order=order,
        is_active=True,
    )


def option(value: str, description: str, label: str | None = None, order: int = 1):
    return FieldOptionCreate(
        option_value=value,
        display_label=label or value,
        description=description,
        display_order=order,
        is_active=True,
    )


def make_prompt_metadata(db: Session):
    db.execute(delete(AIPromptSettings))
    db.flush()
    ensure_existing_metadata_complete_for_test(db)
    demographics = group(db, "Prompt Demographics", 9001)
    treatment = group(db, "Prompt Treatment", 9002)
    metadata_service.create_field_definition(db, field_payload(db, demographics.id, "number", f"prompt_age_{uuid4().hex[:6]}", "Prompt Age", 1))
    metadata_service.create_field_definition(db, field_payload(db, demographics.id, "text", f"prompt_year_{uuid4().hex[:6]}", "Prompt Year", 2))
    metadata_service.create_field_definition(db, field_payload(db, treatment.id, "date", f"prompt_date_{uuid4().hex[:6]}", "Prompt Date", 1))
    metadata_service.create_field_definition(db, field_payload(db, treatment.id, "boolean", f"prompt_binary_{uuid4().hex[:6]}", "Prompt Binary", 2))
    category_a_key = f"prompt_category_a_{uuid4().hex[:6]}"
    category_b_key = f"prompt_category_b_{uuid4().hex[:6]}"
    category_a = metadata_service.create_field_definition_with_options(
        db,
        FieldDefinitionCreateWithOptions(
            field=field_payload(db, treatment.id, "category", category_a_key, "Prompt Category A", 3),
            options=[
                option("Yes", "Yes means category A was reported.", order=1),
                option("No", "No means category A was not reported.", order=2),
            ],
        ),
    )
    category_b = metadata_service.create_field_definition_with_options(
        db,
        FieldDefinitionCreateWithOptions(
            field=field_payload(db, treatment.id, "category", category_b_key, "Prompt Category B", 4),
            options=[
                option("Yes", "Yes means category B was reported, scoped to B.", "Yes label", 1),
                option("NM", "NM means category B was not mentioned.", order=2),
            ],
        ),
    )
    return category_a, category_b


def ensure_existing_metadata_complete_for_test(db: Session) -> None:
    db.execute(
        text(
            "update field_groups set description = 'Reviewed group description for prompt tests.' "
            "where lower(description) like 'todo:%'"
        )
    )
    db.execute(
        text(
            "update field_definitions set description = 'Reviewed field description for prompt tests.' "
            "where lower(description) like 'todo:%'"
        )
    )
    db.execute(
        text(
            "update field_options set description = 'Reviewed option description for prompt tests.' "
            "where lower(description) like 'todo:%'"
        )
    )
    db.flush()


def extract_json_template(prompt: str) -> dict:
    match = re.search(r"Use this structure:\n\n(?P<json>\{.*?\})\n\nFor every identified case", prompt, re.S)
    assert match is not None
    return json.loads(match.group("json"))


def test_prompt_contains_three_parts_and_canonical_rules(db: Session):
    category_a, category_b = make_prompt_metadata(db)
    generated = prompt_service().get_prompt(db)
    prompt = generated.prompt

    assert prompt.startswith(EXTRACTION_PROMPT_INTRODUCTION)
    assert "Return only one valid JSON object." in prompt
    assert "zero, one, or multiple patients or cases" in prompt
    assert "Do not merge clearly distinct patients" in prompt
    assert "Do not split one patient into multiple case objects" in prompt
    assert "Order the returned case objects" in prompt
    assert "number_of_cases" in prompt
    assert "cases" in prompt
    assert "Markdown" in prompt
    assert "Do not guess." in prompt
    assert "Every field key listed below must appear exactly once inside every case object" in prompt
    assert "Category meanings apply only to the field under which they are listed." in prompt
    assert 'The value 30 must remain "30" and must never become "3".' in prompt
    assert "Return a string in YYYY-MM-DD format." in prompt
    assert "Return true, false, or null." in prompt
    assert "## Group: Prompt Demographics" in prompt
    assert "## Group: Prompt Treatment" in prompt
    assert "Prompt Demographics group description from test metadata." in prompt
    assert f"Key: `{category_a.field_key}`" in prompt
    assert f"Key: `{category_b.field_key}`" in prompt
    assert "Yes means category A was reported." in prompt
    assert "Yes means category B was reported, scoped to B." in prompt
    assert "Display label: Yes label" in prompt
    assert "## Required JSON structure" in prompt
    template = extract_json_template(prompt)
    assert set(template) == {"number_of_cases", "cases"}
    assert template["number_of_cases"] == 1
    assert category_a.field_key in template["cases"][0]
    assert category_b.field_key in template["cases"][0]
    assert all(value is None for value in template["cases"][0].values())


def test_prompt_json_template_uses_dynamic_active_field_keys(db: Session):
    category_a, _category_b = make_prompt_metadata(db)
    generated = prompt_service().get_prompt(db)
    template = extract_json_template(generated.prompt)

    assert category_a.field_key in template["cases"][0]
    assert "not_a_real_static_example_key" not in template
    assert list(template["cases"][0]).count(category_a.field_key) == 1

    metadata_service.update_field_definition(db, category_a.id, FieldDefinitionUpdate(is_active=False))
    regenerated = prompt_service().get_prompt(db)
    updated_template = extract_json_template(regenerated.prompt)
    assert category_a.field_key not in updated_template["cases"][0]


def test_prompt_is_deterministic_and_cache_reuses_memory(db: Session):
    make_prompt_metadata(db)
    service = prompt_service()
    first = service.get_prompt(db)
    second = service.get_prompt(db)

    assert first.prompt == second.prompt
    assert first.prompt_sha256 == second.prompt_sha256
    assert second.is_cached is True
    assert second.was_regenerated is False


def test_metadata_changes_invalidate_and_regenerate_prompt(db: Session):
    category_a, _category_b = make_prompt_metadata(db)
    service = prompt_service()
    first = service.get_prompt(db)
    revision_before = get_metadata_revision(db)

    metadata_service.update_field_definition(
        db,
        category_a.id,
        FieldDefinitionUpdate(description="Changed prompt description from test metadata."),
    )
    revision_after = get_metadata_revision(db)
    second = service.get_prompt(db)

    assert revision_after > revision_before
    assert second.is_cached is False
    assert second.was_regenerated is True
    assert "Changed prompt description from test metadata." in second.prompt
    assert first.prompt_sha256 != second.prompt_sha256
    assert "prompt_invalidated_after_metadata_change" in set(db.scalars(select(MetadataChangeLog.action)).all())


def test_record_changes_do_not_invalidate_prompt_cache(db: Session):
    make_prompt_metadata(db)
    service = prompt_service()
    first = service.get_prompt(db)
    revision_before = get_metadata_revision(db)

    record_service.create_record(db, RecordCreate())
    second = service.get_prompt(db)

    assert get_metadata_revision(db) == revision_before
    assert second.is_cached is True
    assert second.prompt_sha256 == first.prompt_sha256


def test_force_regenerate_ignores_valid_cache(db: Session):
    make_prompt_metadata(db)
    service = prompt_service()
    first = service.get_prompt(db)
    second = service.force_regenerate(db)

    assert second.is_cached is False
    assert second.was_regenerated is True
    assert second.prompt == first.prompt
    assert second.prompt_sha256 == first.prompt_sha256


def test_prompt_generation_blocked_when_metadata_description_requires_review(db: Session):
    ensure_existing_metadata_complete_for_test(db)
    group_obj = group(db, "Prompt Blocked", 9900)
    metadata_service.create_field_definition_with_options(
        db,
        FieldDefinitionCreateWithOptions(
            field=field_payload(db, group_obj.id, "category", f"prompt_blocked_{uuid4().hex[:6]}", "Prompt Blocked", 1),
            options=[option("Maybe", "TODO: Clarify this option before extraction.")],
        ),
    )

    with pytest.raises(ExtractionPromptMetadataIncomplete):
        prompt_service().get_prompt(db)
