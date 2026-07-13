from typing import Any

from pydantic import BaseModel, ConfigDict


class ApiError(BaseModel):
    field_key: str | None = None
    display_name: str | None = None
    error_code: str
    message: str


class OrmModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


JsonValue = str | int | float | bool | None | list[Any] | dict[str, Any]
