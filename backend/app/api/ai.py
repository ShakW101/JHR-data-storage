from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.ai.exceptions import ExtractionPromptMetadataIncomplete
from app.ai.extraction_prompt_service import extraction_prompt_service
from app.ai.schemas import GeneratedExtractionPrompt, ExtractionPromptStatus
from app.database.session import get_db

router = APIRouter(prefix="/ai", tags=["ai"])


@router.get("/extraction-prompt", response_model=GeneratedExtractionPrompt)
def get_extraction_prompt(db: Session = Depends(get_db)):
    try:
        return extraction_prompt_service.get_prompt(db)
    except ExtractionPromptMetadataIncomplete as exc:
        raise _metadata_incomplete_error(exc) from exc


@router.get("/extraction-prompt/status", response_model=ExtractionPromptStatus)
def extraction_prompt_status(db: Session = Depends(get_db)):
    return extraction_prompt_service.status(db)


@router.post("/extraction-prompt/regenerate", response_model=GeneratedExtractionPrompt)
def regenerate_extraction_prompt(db: Session = Depends(get_db)):
    try:
        return extraction_prompt_service.force_regenerate(db)
    except ExtractionPromptMetadataIncomplete as exc:
        raise _metadata_incomplete_error(exc) from exc


def _metadata_incomplete_error(exc: ExtractionPromptMetadataIncomplete) -> HTTPException:
    status = exc.status
    return HTTPException(
        status_code=409,
        detail={
            "error_code": exc.error_code,
            "message": str(exc),
            "missing_groups": status["missing_group_descriptions"],
            "missing_fields": status["missing_field_descriptions"],
            "missing_options": status["missing_option_descriptions"],
            "placeholder_descriptions": status["placeholder_descriptions"],
        },
    )
