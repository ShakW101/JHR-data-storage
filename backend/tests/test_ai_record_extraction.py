from __future__ import annotations

from io import BytesIO
import json
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import UploadFile
from sqlalchemy import delete, select, text
from sqlalchemy.orm import Session

from app.ai.config import (
    AI_EXTRACTION_MAX_OUTPUT_TOKENS,
    AI_EXTRACTION_MODEL,
    AI_EXTRACTION_PDF_DETAIL,
    AI_EXTRACTION_REASONING_EFFORT,
    MAX_AI_EXTRACTED_CASES,
)
from app.ai.exceptions import AIExtractionError
from app.ai.extraction_metadata import ExtractionCategoryOption, ExtractionField, ExtractionGroup, ExtractionMetadata
from app.ai.extraction_prompt_cache import ExtractionPromptCache
from app.ai.extraction_prompt_service import ExtractionPromptService
from app.ai.prompt_settings_service import AIPromptSettingsService
from app.ai.extraction_schema_builder import ExtractionSchemaBuilder
from app.ai.record_extraction_service import RecordExtractionService
from app.database.session import engine
from app.integrations.openai.credentials import MemoryCredentialStore
from app.integrations.openai.service import OpenAISettingsService
from app.models.audit import MetadataChangeLog
from app.models.metadata import FieldGroup, FieldType
from app.models.settings import AIPromptSettings
from app.schemas.metadata import FieldDefinitionCreate, FieldDefinitionCreateWithOptions, FieldGroupCreate, FieldOptionCreate
from app.services import metadata_service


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


def ensure_descriptions(db: Session) -> None:
    db.execute(text("update field_groups set description = 'Reviewed test description.' where lower(description) like 'todo:%'"))
    db.execute(text("update field_definitions set description = 'Reviewed test description.' where lower(description) like 'todo:%'"))
    db.execute(text("update field_options set description = 'Reviewed test description.' where lower(description) like 'todo:%'"))
    db.flush()


def create_group(db: Session) -> FieldGroup:
    return metadata_service.create_field_group(
        db,
        FieldGroupCreate(
            group_key=f"ai_extract_{uuid4().hex[:8]}",
            display_name="AI Extraction Test",
            description="Fields used by AI extraction tests.",
            display_order=9900,
            is_active=True,
        ),
    )


def field_payload(db: Session, group_id, type_key: str, key: str, name: str, order: int):
    return FieldDefinitionCreate(
        field_key=key,
        display_name=name,
        description=f"{name} description for AI extraction.",
        field_type_id=type_id(db, type_key),
        field_group_id=group_id,
        display_order=order,
        is_active=True,
        allow_null=True,
        decimal_places=2 if type_key == "number" else None,
    )


def create_test_fields(db: Session) -> ExtractionMetadata:
    ensure_descriptions(db)
    db.execute(delete(AIPromptSettings))
    db.flush()
    group = create_group(db)
    suffix = uuid4().hex[:6]
    age_key = f"ai_age_{suffix}"
    date_key = f"ai_date_{suffix}"
    category_key = f"ai_category_{suffix}"
    metadata_service.create_field_definition(db, field_payload(db, group.id, "number", age_key, "AI Age", 1))
    metadata_service.create_field_definition(db, field_payload(db, group.id, "date", date_key, "AI Date", 2))
    category = metadata_service.create_field_definition_with_options(
        db,
        FieldDefinitionCreateWithOptions(
            field=field_payload(db, group.id, "category", category_key, "AI Category", 3),
            options=[
                FieldOptionCreate(
                    option_value="Yes",
                    display_label="Yes",
                    description="Yes is valid for this test field.",
                    display_order=1,
                    is_active=True,
                ),
                FieldOptionCreate(
                    option_value="No",
                    display_label="No",
                    description="No is valid for this test field.",
                    display_order=2,
                    is_active=True,
                ),
            ],
        ),
    )
    return ExtractionMetadata(
        groups=(
            ExtractionGroup(
                id=group.id,
                display_name=group.display_name,
                description=group.description,
                display_order=group.display_order,
                fields=(
                    ExtractionField(
                        id=uuid4(),
                        display_name="AI Age",
                        field_key=age_key,
                        description="Age as a decimal string.",
                        storage_kind="number",
                        type_label="Number",
                        display_order=1,
                    ),
                    ExtractionField(
                        id=uuid4(),
                        display_name="AI Date",
                        field_key=date_key,
                        description="A real calendar date.",
                        storage_kind="date",
                        type_label="Date",
                        display_order=2,
                    ),
                    ExtractionField(
                        id=category.id,
                        display_name="AI Category",
                        field_key=category_key,
                        description="A field-specific category.",
                        storage_kind="category",
                        type_label="Category",
                        display_order=3,
                        options=tuple(
                            ExtractionCategoryOption(
                                id=option.id,
                                option_value=option.option_value,
                                display_label=option.display_label,
                                description=option.description,
                                display_order=option.display_order,
                            )
                            for option in category.options
                            if option.is_active
                        ),
                    ),
                ),
            ),
        )
    )


class StaticMetadataLoader:
    def __init__(self, metadata: ExtractionMetadata):
        self.metadata = metadata

    def load_active_metadata(self, db: Session) -> ExtractionMetadata:
        return self.metadata


class FakeFiles:
    def __init__(self):
        self.created: list[dict] = []
        self.deleted: list[str] = []

    def create(self, **kwargs):
        self.created.append(kwargs)
        return SimpleNamespace(id="file-test")

    def delete(self, file_id: str):
        self.deleted.append(file_id)


class FakeResponses:
    def __init__(self, output: dict):
        self.output = output
        self.created: list[dict] = []

    def create(self, **kwargs):
        self.created.append(kwargs)
        return SimpleNamespace(
            output_text=json.dumps(self.output),
            status="completed",
            usage=SimpleNamespace(input_tokens=10, output_tokens=5, total_tokens=15),
        )


class FakeOpenAIClient:
    def __init__(self, output: dict):
        self.files = FakeFiles()
        self.responses = FakeResponses(output)


class FakeClientFactory:
    def __init__(self, client: FakeOpenAIClient):
        self.client = client
        self.api_keys: list[str] = []

    def create_client(self, api_key: str):
        self.api_keys.append(api_key)
        return self.client


def upload_pdf(filename: str = "case.pdf", body: bytes = b"%PDF-1.7\ncase") -> UploadFile:
    return UploadFile(file=BytesIO(body), filename=filename, headers={"content-type": "application/pdf"})


def make_service(db: Session, metadata: ExtractionMetadata, output: dict):
    prompt_service = ExtractionPromptService(cache=ExtractionPromptCache(), metadata_loader=StaticMetadataLoader(metadata))
    fake_client = FakeOpenAIClient(output)
    store = MemoryCredentialStore()
    settings_service = OpenAISettingsService(credential_store=store, client_factory=FakeClientFactory(fake_client))
    settings_service.save_api_key(db, "test-secret-ABCD")
    return RecordExtractionService(prompt_service=prompt_service, settings_service=settings_service), fake_client


def test_schema_builder_creates_strict_nullable_field_specific_schema():
    metadata = ExtractionMetadata(
        groups=(
            ExtractionGroup(
                id=uuid4(),
                display_name="Group",
                description="Group description.",
                display_order=1,
                fields=(
                    ExtractionField(uuid4(), "Text", "text_field", "Text description.", "text", "Text", 1),
                    ExtractionField(uuid4(), "Number", "number_field", "Number description.", "number", "Number", 2),
                    ExtractionField(uuid4(), "Date", "date_field", "Date description.", "date", "Date", 3),
                    ExtractionField(uuid4(), "Boolean", "bool_field", "Boolean description.", "boolean", "True/False", 4),
                    ExtractionField(
                        uuid4(),
                        "Category",
                        "category_field",
                        "Category description.",
                        "category",
                        "Category",
                        5,
                        options=(
                            ExtractionCategoryOption(uuid4(), "Yes", "Yes", "Scoped yes.", 1),
                            ExtractionCategoryOption(uuid4(), "NM", "NM", "Scoped missing.", 2),
                        ),
                    ),
                ),
            ),
        )
    )

    schema = ExtractionSchemaBuilder().build(metadata)

    assert schema["additionalProperties"] is False
    assert schema["required"] == ["number_of_cases", "cases"]
    assert schema["properties"]["number_of_cases"]["minimum"] == 0
    assert schema["properties"]["number_of_cases"]["maximum"] == MAX_AI_EXTRACTED_CASES
    case_schema = schema["properties"]["cases"]["items"]
    assert case_schema["additionalProperties"] is False
    assert case_schema["required"] == ["text_field", "number_field", "date_field", "bool_field", "category_field"]
    assert case_schema["properties"]["number_field"]["anyOf"][0]["type"] == "string"
    assert case_schema["properties"]["number_field"]["anyOf"][0]["pattern"] == r"^-?\d+(?:\.\d+)?$"
    assert case_schema["properties"]["category_field"]["anyOf"][0]["enum"] == ["Yes", "NM"]
    assert case_schema["properties"]["bool_field"]["anyOf"][0]["type"] == "boolean"
    assert case_schema["properties"]["date_field"]["anyOf"][0]["pattern"] == r"^\d{4}-\d{2}-\d{2}$"


@pytest.mark.anyio
async def test_record_extraction_uses_prompt_schema_openai_file_and_deletes_remote_file(db: Session):
    metadata = create_test_fields(db)
    AIPromptSettingsService().save_custom_instructions(
        db,
        "If both male and female patients are described together, use the configured combined-sex category.",
    )
    output = {
        "number_of_cases": 1,
        "cases": [
            {
                metadata.fields[0].field_key: "30",
                metadata.fields[1].field_key: "2026-07-16",
                metadata.fields[2].field_key: "Yes",
            }
        ],
    }
    service, client = make_service(db, metadata, output)
    expected_prompt = service.prompt_service.get_prompt(db)

    result = await service.extract(db, pdf=upload_pdf(), client_extraction_id="request-1")

    assert result.number_of_cases == 1
    assert result.cases[0][metadata.fields[0].field_key] == "30"
    assert result.cases[0][metadata.fields[1].field_key] == "2026-07-16"
    assert result.cases[0][metadata.fields[2].field_key] == "Yes"
    assert client.files.created[0]["purpose"] == "user_data"
    assert client.files.deleted == ["file-test"]
    response_request = client.responses.created[0]
    assert response_request["model"] == AI_EXTRACTION_MODEL
    assert response_request["reasoning"] == {"effort": AI_EXTRACTION_REASONING_EFFORT}
    assert response_request["max_output_tokens"] == AI_EXTRACTION_MAX_OUTPUT_TOKENS
    assert response_request["store"] is False
    assert response_request["text"]["format"]["strict"] is True
    assert response_request["input"][0]["content"][0]["file_id"] == "file-test"
    assert response_request["input"][0]["content"][0]["detail"] == AI_EXTRACTION_PDF_DETAIL
    assert response_request["input"][0]["content"][1]["text"] == expected_prompt.prompt
    assert "Return only one valid JSON object." in response_request["input"][0]["content"][1]["text"]
    assert "number_of_cases" in response_request["input"][0]["content"][1]["text"]
    assert "cases" in response_request["input"][0]["content"][1]["text"]
    assert "Researcher-specific extraction instructions" in response_request["input"][0]["content"][1]["text"]
    assert "combined-sex category" in response_request["input"][0]["content"][1]["text"]
    assert "combined-sex category" not in str(response_request["text"]["format"]["schema"])
    audits = set(db.scalars(select(MetadataChangeLog.action)).all())
    assert "ai_extraction_completed" in audits


@pytest.mark.anyio
async def test_invalid_pdf_is_rejected_before_openai_upload(db: Session):
    metadata = create_test_fields(db)
    service, client = make_service(db, metadata, {"number_of_cases": 0, "cases": []})

    with pytest.raises(AIExtractionError) as exc:
        await service.extract(db, pdf=upload_pdf("bad.pdf", b"not a pdf"))

    assert exc.value.code == "AI_EXTRACTION_INVALID_PDF"
    assert client.files.created == []


@pytest.mark.anyio
async def test_missing_api_key_blocks_before_openai_upload(db: Session):
    metadata = create_test_fields(db)
    prompt_service = ExtractionPromptService(cache=ExtractionPromptCache(), metadata_loader=StaticMetadataLoader(metadata))
    client = FakeOpenAIClient({})
    settings_service = OpenAISettingsService(
        credential_store=MemoryCredentialStore(),
        client_factory=FakeClientFactory(client),
    )
    service = RecordExtractionService(prompt_service=prompt_service, settings_service=settings_service)

    with pytest.raises(AIExtractionError) as exc:
        await service.extract(db, pdf=upload_pdf())

    assert exc.value.code == "AI_EXTRACTION_KEY_NOT_CONFIGURED"
    assert client.files.created == []


@pytest.mark.anyio
async def test_invalid_openai_values_are_rejected_without_corrupting_valid_numbers(db: Session):
    metadata = create_test_fields(db)
    output = {
        "number_of_cases": 1,
        "cases": [
            {
                metadata.fields[0].field_key: "120",
                metadata.fields[1].field_key: "2026-02-31",
                metadata.fields[2].field_key: "Maybe",
            }
        ],
    }
    service, _client = make_service(db, metadata, output)

    with pytest.raises(AIExtractionError) as exc:
        await service.extract(db, pdf=upload_pdf())

    assert exc.value.code == "AI_EXTRACTION_RESPONSE_INVALID"
    assert "valid calendar date" in str(exc.value)


@pytest.mark.anyio
async def test_zero_case_response_is_accepted(db: Session):
    metadata = create_test_fields(db)
    service, _client = make_service(db, metadata, {"number_of_cases": 0, "cases": []})

    result = await service.extract(db, pdf=upload_pdf())

    assert result.number_of_cases == 0
    assert result.cases == []


@pytest.mark.anyio
async def test_count_mismatch_and_too_many_cases_are_rejected(db: Session):
    metadata = create_test_fields(db)
    first_case = {field.field_key: None for field in metadata.fields}

    mismatch_service, _client = make_service(db, metadata, {"number_of_cases": 2, "cases": [first_case]})
    with pytest.raises(AIExtractionError) as mismatch:
        await mismatch_service.extract(db, pdf=upload_pdf())
    assert mismatch.value.code == "AI_EXTRACTION_RESPONSE_INVALID"

    too_many_service, _client = make_service(
        db,
        metadata,
        {"number_of_cases": MAX_AI_EXTRACTED_CASES + 1, "cases": []},
    )
    with pytest.raises(AIExtractionError) as too_many:
        await too_many_service.extract(db, pdf=upload_pdf())
    assert too_many.value.code == "AI_EXTRACTION_RESPONSE_INVALID"
    assert "more cases" in str(too_many.value)
