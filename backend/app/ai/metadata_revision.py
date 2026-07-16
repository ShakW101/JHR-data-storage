from __future__ import annotations

from sqlalchemy.orm import Session

from app.ai.extraction_prompt_cache import extraction_prompt_cache
from app.models.audit import MetadataChangeLog
from app.models.settings import MetadataState

METADATA_STATE_ID = 1


def get_metadata_revision(db: Session) -> int:
    state = _get_or_create_state(db)
    return state.metadata_revision


def mark_extraction_metadata_changed(db: Session, *, trigger: str) -> int:
    state = _get_or_create_state(db)
    state.metadata_revision += 1
    db.add(
        MetadataChangeLog(
            entity_type="ai_extraction_prompt",
            entity_id=None,
            entity_key="extraction_prompt",
            action="prompt_invalidated_after_metadata_change",
            new_value_json={"metadata_revision": state.metadata_revision, "trigger": trigger},
            change_source="metadata",
        )
    )
    return state.metadata_revision


def invalidate_prompt_cache_after_commit() -> None:
    extraction_prompt_cache.invalidate()


def _get_or_create_state(db: Session) -> MetadataState:
    state = db.get(MetadataState, METADATA_STATE_ID)
    if state is None:
        state = MetadataState(id=METADATA_STATE_ID, metadata_revision=1)
        db.add(state)
        db.flush()
    return state
