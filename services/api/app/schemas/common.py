from typing import Any

from pydantic import BaseModel


class ErrorBody(BaseModel):
    code: str
    message: str


class ErrorResponse(BaseModel):
    error: ErrorBody


def error_dict(code: str, message: str) -> dict[str, Any]:
    return {"error": {"code": code, "message": message}}