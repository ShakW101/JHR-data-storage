from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.models.metadata import FieldOption
from app.schemas.metadata import (
    DescriptionStatusRead,
    DeleteConfirmation,
    FieldDefinitionCreate,
    FieldDefinitionCreateWithOptions,
    FieldDefinitionRead,
    FieldDefinitionUpdate,
    FieldGroupCreate,
    FieldGroupReorder,
    FieldGroupRead,
    FieldGroupUpdate,
    FieldGroupUsageRead,
    FieldOptionCreate,
    FieldOptionRead,
    FieldOptionUpdate,
    FieldTypeRead,
    FieldUsageRead,
    MetadataAuditRead,
    OptionUsageRead,
)
from app.services import metadata_service

router = APIRouter(prefix="/metadata", tags=["metadata"])


@router.get("/field-types", response_model=list[FieldTypeRead])
def field_types(db: Session = Depends(get_db)) -> list:
    return metadata_service.list_field_types(db)


@router.get("/description-status", response_model=DescriptionStatusRead)
def description_status(db: Session = Depends(get_db)) -> dict:
    return metadata_service.description_status(db)


@router.get("/field-groups", response_model=list[FieldGroupRead])
def field_groups(db: Session = Depends(get_db)) -> list:
    return metadata_service.list_field_groups(db)


@router.post("/field-groups", response_model=FieldGroupRead)
def create_group(payload: FieldGroupCreate, db: Session = Depends(get_db)):
    try:
        return metadata_service.create_field_group(db, payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail={"error_code": "invalid_group", "message": str(exc)}) from exc


@router.patch("/field-groups/{group_id}", response_model=FieldGroupRead)
def update_group(group_id: UUID, payload: FieldGroupUpdate, db: Session = Depends(get_db)):
    try:
        return metadata_service.update_field_group(db, group_id, payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail={"error_code": "invalid_group", "message": str(exc)}) from exc


@router.delete("/field-groups/{group_id}", status_code=204)
def delete_group(group_id: UUID, payload: DeleteConfirmation, db: Session = Depends(get_db)) -> None:
    try:
        metadata_service.delete_field_group(db, group_id, payload)
    except metadata_service.MetadataConflictError as exc:
        raise HTTPException(
            status_code=409,
            detail={"error_code": "group_in_use", "message": str(exc), "usage_count": exc.usage_count},
        ) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail={"error_code": "invalid_confirmation", "message": str(exc)}) from exc


@router.post("/field-groups/reorder", response_model=list[FieldGroupRead])
def reorder_groups(payload: FieldGroupReorder, db: Session = Depends(get_db)) -> list:
    try:
        return metadata_service.reorder_field_groups(db, payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail={"error_code": "invalid_group_order", "message": str(exc)}) from exc


@router.get("/field-groups/{group_id}/usage", response_model=FieldGroupUsageRead)
def group_usage(group_id: UUID, db: Session = Depends(get_db)) -> dict:
    return metadata_service.field_group_usage(db, group_id)


@router.get("/fields", response_model=list[FieldDefinitionRead])
def fields(include_inactive: bool = True, db: Session = Depends(get_db)) -> list:
    return metadata_service.list_field_definitions(db, include_inactive=include_inactive)


@router.post("/fields", response_model=FieldDefinitionRead)
def create_field(payload: FieldDefinitionCreate, db: Session = Depends(get_db)):
    try:
        return metadata_service.create_field_definition(db, payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/fields/with-options", response_model=FieldDefinitionRead)
def create_field_with_options(payload: FieldDefinitionCreateWithOptions, db: Session = Depends(get_db)):
    try:
        return metadata_service.create_field_definition_with_options(db, payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail={"error_code": "invalid_metadata", "message": str(exc)}) from exc


@router.patch("/fields/{field_id}", response_model=FieldDefinitionRead)
def update_field(field_id: UUID, payload: FieldDefinitionUpdate, db: Session = Depends(get_db)):
    try:
        return metadata_service.update_field_definition(db, field_id, payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/fields/{field_id}", status_code=204)
def delete_field(field_id: UUID, payload: DeleteConfirmation, db: Session = Depends(get_db)) -> None:
    try:
        metadata_service.delete_field_definition(db, field_id, payload)
    except metadata_service.MetadataConflictError as exc:
        raise HTTPException(
            status_code=409,
            detail={"error_code": "field_in_use", "message": str(exc), "usage_count": exc.usage_count},
        ) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail={"error_code": "invalid_confirmation", "message": str(exc)}) from exc


@router.get("/fields/{field_id}/usage", response_model=FieldUsageRead)
def field_usage(field_id: UUID, db: Session = Depends(get_db)) -> dict:
    return metadata_service.field_usage(db, field_id)


@router.get("/fields/{field_id}/options", response_model=list[FieldOptionRead])
def field_options(field_id: UUID, db: Session = Depends(get_db)) -> list:
    return metadata_service.list_field_options(db, field_id)


@router.post("/fields/{field_id}/options", response_model=FieldOptionRead)
def create_option(field_id: UUID, payload: FieldOptionCreate, db: Session = Depends(get_db)):
    try:
        return metadata_service.create_field_option(db, field_id, payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail={"error_code": "invalid_option", "message": str(exc)}) from exc


@router.patch("/fields/{field_id}/options/{option_id}", response_model=FieldOptionRead)
def update_field_option(field_id: UUID, option_id: UUID, payload: FieldOptionUpdate, db: Session = Depends(get_db)):
    try:
        option = metadata_service.update_field_option(db, option_id, payload)
        if option.field_definition_id != field_id:
            raise HTTPException(status_code=404, detail="Option not found for this field")
        return option
    except ValueError as exc:
        raise HTTPException(status_code=400, detail={"error_code": "invalid_option", "message": str(exc)}) from exc


@router.delete("/fields/{field_id}/options/{option_id}", status_code=204)
def delete_field_option(
    field_id: UUID, option_id: UUID, payload: DeleteConfirmation, db: Session = Depends(get_db)
) -> None:
    option = db.get(FieldOption, option_id)
    if option is None or option.field_definition_id != field_id:
        raise HTTPException(status_code=404, detail="Option not found for this field")
    try:
        metadata_service.delete_field_option(db, option_id, payload)
    except metadata_service.MetadataConflictError as exc:
        raise HTTPException(
            status_code=409,
            detail={"error_code": "option_in_use", "message": str(exc), "usage_count": exc.usage_count},
        ) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail={"error_code": "invalid_confirmation", "message": str(exc)}) from exc


@router.get("/fields/{field_id}/options/{option_id}/usage", response_model=OptionUsageRead)
def option_usage(field_id: UUID, option_id: UUID, db: Session = Depends(get_db)) -> dict:
    option = db.get(FieldOption, option_id)
    if option is None or option.field_definition_id != field_id:
        raise HTTPException(status_code=404, detail="Option not found for this field")
    return metadata_service.option_usage(db, option_id)


@router.patch("/options/{option_id}", response_model=FieldOptionRead)
def update_option(option_id: UUID, payload: FieldOptionUpdate, db: Session = Depends(get_db)):
    try:
        return metadata_service.update_field_option(db, option_id, payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail={"error_code": "invalid_option", "message": str(exc)}) from exc


@router.delete("/options/{option_id}", status_code=204)
def delete_option(option_id: UUID, payload: DeleteConfirmation, db: Session = Depends(get_db)) -> None:
    try:
        metadata_service.delete_field_option(db, option_id, payload)
    except metadata_service.MetadataConflictError as exc:
        raise HTTPException(
            status_code=409,
            detail={"error_code": "option_in_use", "message": str(exc), "usage_count": exc.usage_count},
        ) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail={"error_code": "invalid_confirmation", "message": str(exc)}) from exc


@router.get("/audit", response_model=list[MetadataAuditRead])
def metadata_audit(
    entity_type: str | None = None, entity_id: UUID | None = None, db: Session = Depends(get_db)
) -> list:
    return metadata_service.list_metadata_audit(db, entity_type=entity_type, entity_id=entity_id)
