from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy import delete, select, text
from sqlalchemy.orm import Session
import pytest

from app.ai.extraction_prompt_cache import ExtractionPromptCache, extraction_prompt_cache
from app.ai.extraction_prompt_service import ExtractionPromptService, extraction_prompt_service
from app.ai.metadata_revision import get_metadata_revision
from app.ai.prompt_settings_service import (
    AI_CUSTOM_INSTRUCTIONS_MAX_LENGTH,
    AIPromptSettingsService,
    CustomInstructionsError,
)
from app.database.session import engine, get_db
from app.main import app
from app.models.audit import MetadataChangeLog
from app.models.settings import AIPromptSettings


@pytest.fixture()
def db() -> Session:
    connection = engine.connect()
    transaction = connection.begin()
    session = Session(bind=connection, expire_on_commit=False)
    try:
        yield session
    finally:
        extraction_prompt_cache.invalidate()
        session.close()
        if transaction.is_active:
            transaction.rollback()
        connection.close()


def ensure_descriptions(db: Session) -> None:
    db.execute(
        text(
            "update field_groups set description = 'Reviewed description.' "
            "where description is null or length(btrim(description)) = 0 or lower(description) like 'todo:%'"
        )
    )
    db.execute(
        text(
            "update field_definitions set description = 'Reviewed description.' "
            "where description is null or length(btrim(description)) = 0 or lower(description) like 'todo:%'"
        )
    )
    db.execute(
        text(
            "update field_options set description = 'Reviewed description.' "
            "where description is null or length(btrim(description)) = 0 or lower(description) like 'todo:%'"
        )
    )
    db.flush()


def reset_custom_settings(db: Session) -> None:
    db.execute(delete(AIPromptSettings))
    db.flush()
    extraction_prompt_cache.invalidate()


def prompt_service() -> ExtractionPromptService:
    return ExtractionPromptService(cache=ExtractionPromptCache())


@pytest.fixture()
def client(db: Session) -> TestClient:
    def override_db():
        yield db

    app.dependency_overrides[get_db] = override_db
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()


def test_custom_instructions_default_save_blank_and_clear(db: Session):
    reset_custom_settings(db)
    service = AIPromptSettingsService()

    default = service.get_custom_instructions(db)
    assert default.text is None
    assert default.enabled is False

    saved = service.save_custom_instructions(db, "  First rule.\r\n\r\nSecond rule.  ")
    assert saved.text == "First rule.\n\nSecond rule."
    assert saved.enabled is True
    assert saved.sha256

    blank = service.save_custom_instructions(db, "   ")
    assert blank.text is None
    assert blank.enabled is False

    saved_again = service.save_custom_instructions(db, "Keep zeros such as 30 intact.")
    assert saved_again.enabled is True
    cleared = service.clear_custom_instructions(db)
    assert cleared.text is None
    assert cleared.enabled is False


def test_custom_instructions_reject_invalid_or_too_long_text(db: Session):
    reset_custom_settings(db)
    service = AIPromptSettingsService()
    too_long = "x" * (AI_CUSTOM_INSTRUCTIONS_MAX_LENGTH + 1)

    try:
        service.save_custom_instructions(db, too_long)
    except CustomInstructionsError as exc:
        assert exc.code == "CUSTOM_INSTRUCTIONS_TOO_LONG"
    else:
        raise AssertionError("Expected long custom instructions to fail.")

    try:
        service.save_custom_instructions(db, "bad\x00text")
    except CustomInstructionsError as exc:
        assert exc.code == "CUSTOM_INSTRUCTIONS_INVALID_TEXT"
    else:
        raise AssertionError("Expected null-byte custom instructions to fail.")


def test_custom_instructions_prompt_placement_and_blank_checksum_round_trip(db: Session):
    reset_custom_settings(db)
    ensure_descriptions(db)
    settings = AIPromptSettingsService()
    service = prompt_service()

    original = service.get_prompt(db)
    assert "Researcher-specific extraction instructions" not in original.prompt
    assert original.prompt.rstrip().endswith("Return only the completed JSON object.")

    custom_text = (
        "If both male and female patients are described in the same patient group, use the "
        "configured combined-sex category where available."
    )
    settings.save_custom_instructions(db, custom_text)
    active = service.get_prompt(db)

    json_index = active.prompt.index("## Required JSON structure")
    custom_index = active.prompt.index("## Researcher-specific extraction instructions")
    final_index = active.prompt.rindex("Return only the completed JSON object.")
    assert json_index < custom_index < final_index
    assert active.prompt.count("BEGIN RESEARCHER-SPECIFIC EXTRACTION INSTRUCTIONS") == 1
    assert active.prompt.count("END RESEARCHER-SPECIFIC EXTRACTION INSTRUCTIONS") == 1
    assert custom_text in active.prompt
    assert "Return explanations" in active.prompt
    assert "Add a new JSON key" in active.prompt
    assert "relationships between existing fields" in active.prompt
    assert active.prompt_sha256 != original.prompt_sha256
    assert active.custom_instructions_enabled is True

    settings.clear_custom_instructions(db)
    cleared = service.get_prompt(db)
    assert "Researcher-specific extraction instructions" not in cleared.prompt
    assert cleared.prompt == original.prompt
    assert cleared.prompt_sha256 == original.prompt_sha256


def test_custom_instruction_changes_invalidate_prompt_and_audit_safely(db: Session):
    reset_custom_settings(db)
    ensure_descriptions(db)
    service = prompt_service()
    settings = AIPromptSettingsService()
    first = service.get_prompt(db)

    saved = settings.save_custom_instructions(db, "Do not overwrite response format.")
    status = service.status(db)

    assert saved.prompt_regeneration_required is True
    assert status["regeneration_required"] is True
    second = service.get_prompt(db)
    assert second.prompt_sha256 != first.prompt_sha256
    payloads = [
        row.new_value_json
        for row in db.scalars(select(MetadataChangeLog).where(MetadataChangeLog.entity_type == "ai_prompt_settings"))
    ]
    assert payloads
    assert "Do not overwrite response format." not in str(payloads)
    assert any(payload.get("sha256") for payload in payloads if payload)


def test_successful_custom_instruction_save_marks_global_prompt_stale_and_regenerates(db: Session):
    reset_custom_settings(db)
    ensure_descriptions(db)
    settings = AIPromptSettingsService()

    original = extraction_prompt_service.force_regenerate(db)
    fresh_state = extraction_prompt_cache.state()
    assert fresh_state.is_generated is True
    assert fresh_state.regeneration_required is False

    saved = settings.save_custom_instructions(db, "Use the configured category when patient sex is mixed.")
    stale_state = extraction_prompt_cache.state()

    assert saved.prompt_regeneration_required is True
    assert stale_state.is_generated is True
    assert stale_state.regeneration_required is True
    assert extraction_prompt_service.status(db)["regeneration_required"] is True

    regenerated = extraction_prompt_service.get_prompt(db)
    regenerated_state = extraction_prompt_cache.state()
    assert regenerated.prompt_sha256 != original.prompt_sha256
    assert "Use the configured category when patient sex is mixed." in regenerated.prompt
    assert regenerated.was_regenerated is True
    assert regenerated_state.regeneration_required is False
    assert regenerated_state.custom_instructions_revision == saved.revision
    assert regenerated.metadata_revision == get_metadata_revision(db)


def test_normalized_identical_save_does_not_increment_revision_or_invalidate_global_prompt(db: Session):
    reset_custom_settings(db)
    ensure_descriptions(db)
    settings = AIPromptSettingsService()
    settings.save_custom_instructions(db, "Apply this rule.")
    extraction_prompt_service.force_regenerate(db)
    state_before = extraction_prompt_cache.state()
    revision_before = get_metadata_revision(db)

    saved_again = settings.save_custom_instructions(db, "  Apply this rule.  ")
    state_after = extraction_prompt_cache.state()

    assert saved_again.prompt_regeneration_required is False
    assert get_metadata_revision(db) == revision_before
    assert state_after.regeneration_required is False
    assert state_after.prompt_sha256 == state_before.prompt_sha256


def test_loading_custom_instructions_does_not_invalidate_global_prompt(db: Session):
    reset_custom_settings(db)
    ensure_descriptions(db)
    settings = AIPromptSettingsService()
    settings.save_custom_instructions(db, "Existing saved rule.")
    extraction_prompt_service.force_regenerate(db)
    state_before = extraction_prompt_cache.state()
    revision_before = get_metadata_revision(db)

    loaded = settings.get_custom_instructions(db)
    state_after = extraction_prompt_cache.state()

    assert loaded.text == "Existing saved rule."
    assert get_metadata_revision(db) == revision_before
    assert state_after.regeneration_required is False
    assert state_after.prompt_sha256 == state_before.prompt_sha256


@pytest.mark.parametrize(
    ("initial_text", "new_text"),
    [
        (None, "Save fails before commit."),
        ("Existing saved rule.", ""),
    ],
)
def test_failed_custom_instruction_save_or_clear_does_not_invalidate_global_prompt(
    db: Session,
    monkeypatch: pytest.MonkeyPatch,
    initial_text: str | None,
    new_text: str,
):
    reset_custom_settings(db)
    ensure_descriptions(db)
    settings = AIPromptSettingsService()
    if initial_text is not None:
        settings.save_custom_instructions(db, initial_text)
    extraction_prompt_service.force_regenerate(db)
    state_before = extraction_prompt_cache.state()

    def fail_commit():
        raise RuntimeError("database commit failed")

    monkeypatch.setattr(db, "commit", fail_commit)
    with pytest.raises(RuntimeError, match="database commit failed"):
        settings.save_custom_instructions(db, new_text)

    state_after_failure = extraction_prompt_cache.state()
    assert state_after_failure.regeneration_required is False
    assert state_after_failure.prompt_sha256 == state_before.prompt_sha256

    monkeypatch.undo()
    db.rollback()


def test_clear_custom_instructions_marks_prompt_stale_and_removes_section(db: Session):
    reset_custom_settings(db)
    ensure_descriptions(db)
    settings = AIPromptSettingsService()

    no_custom = extraction_prompt_service.force_regenerate(db)
    settings.save_custom_instructions(db, "Keep country values exactly as reported.")
    with_custom = extraction_prompt_service.get_prompt(db)
    assert "Researcher-specific extraction instructions" in with_custom.prompt

    cleared_settings = settings.clear_custom_instructions(db)
    stale_state = extraction_prompt_cache.state()
    assert cleared_settings.prompt_regeneration_required is True
    assert stale_state.regeneration_required is True

    cleared_prompt = extraction_prompt_service.get_prompt(db)
    assert "Researcher-specific extraction instructions" not in cleared_prompt.prompt
    assert cleared_prompt.prompt == no_custom.prompt
    assert cleared_prompt.prompt_sha256 == no_custom.prompt_sha256
    assert extraction_prompt_cache.state().regeneration_required is False


def test_copy_prompt_endpoint_regenerates_after_custom_instruction_change(db: Session, client: TestClient):
    reset_custom_settings(db)
    ensure_descriptions(db)
    original = client.get("/ai/extraction-prompt")
    assert original.status_code == 200
    original_body = original.json()
    assert "Always preserve NM as distinct from No." not in original_body["prompt"]

    AIPromptSettingsService().save_custom_instructions(db, "Always preserve NM as distinct from No.")
    assert extraction_prompt_cache.state().regeneration_required is True

    response = client.get("/ai/extraction-prompt")
    assert response.status_code == 200
    body = response.json()
    assert body["is_cached"] is False
    assert body["was_regenerated"] is True
    assert body["prompt_sha256"] != original_body["prompt_sha256"]
    assert "Always preserve NM as distinct from No." in body["prompt"]
    assert extraction_prompt_cache.state().regeneration_required is False
