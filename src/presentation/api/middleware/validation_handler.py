# src/presentation/api/middleware/validation_handler.py
from datetime import datetime, timezone
import traceback
from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from src.domain.exceptions import DomainValidationException


async def _build_422_response(request: Request, details: list[dict]) -> JSONResponse:
    """Общий сборщик ответа 422 в едином формате API"""
    error_response = {
        "detail": details,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "path": request.url.path,
        "method": request.method,
    }

    if request.method in ["POST", "PUT", "PATCH"]:
        try:
            body = await request.body()
            if body:
                error_response["body_preview"] = body[:1000].decode("utf-8", errors="ignore")
        except Exception:
            error_response["body_error"] = "Could not read request body"

    if hasattr(request.app, "debug") and request.app.debug:
        error_response["debug"] = {
            "traceback": traceback.format_exc().split("\n"),
        }

    return JSONResponse(status_code=422, content=error_response)


async def validation_exception_handler(
    request: Request, 
    exc: RequestValidationError
) -> JSONResponse:
    """Обработчик ошибок Pydantic"""
    details = [
        {
            "loc": err["loc"],
            "msg": err["msg"],
            "type": err["type"],
        }
        for err in exc.errors()
    ]
    return await _build_422_response(request, details)


async def domain_validation_exception_handler(
    request: Request, 
    exc: DomainValidationException
) -> JSONResponse:
    """Обработчик ошибок валидации Value Objects"""
    loc = ["body", exc.field] if exc.field else ["domain"]
    details = [
        {
            "loc": loc,
            "msg": exc.message,
            "type": "domain_validation_error",
        }
    ]
    return await _build_422_response(request, details)
