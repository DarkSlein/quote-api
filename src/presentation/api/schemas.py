from typing import Union
from pydantic import BaseModel


class ErrorResponse(BaseModel):
    """
    Generic error response.

    `detail` is `str` for handler-produced errors (e.g. 409) and
    `dict` for HTTPException raised with a structured payload (e.g. 404/500
    from quote endpoints, which include a traceback).
    """
    detail: Union[str, dict]


class ValidationErrorDetail(BaseModel):
    loc: list[Union[str, int]]
    msg: str
    type: str


class ValidationErrorResponse(BaseModel):
    """Shape returned by validation_exception_handler and domain_validation_exception_handler."""
    detail: list[ValidationErrorDetail]
    timestamp: str
    path: str
    method: str