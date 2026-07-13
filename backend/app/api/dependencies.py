from fastapi import HTTPException

from app.schemas.common import ApiError
from app.validation.engine import ValidationFailure


def http_404(message: str) -> HTTPException:
    return HTTPException(status_code=404, detail=message)


def http_bad_request(message: str) -> HTTPException:
    return HTTPException(status_code=400, detail=message)


def validation_http_error(exc: ValidationFailure) -> HTTPException:
    return HTTPException(status_code=422, detail=[err.model_dump() for err in exc.errors])


def api_error(code: str, message: str) -> dict:
    return ApiError(error_code=code, message=message).model_dump()
