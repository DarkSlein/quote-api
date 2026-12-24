from datetime import datetime, timezone
import traceback
from fastapi import Request, status, HTTPException
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
import structlog

logger = structlog.get_logger()


class DebugExceptionMiddleware:
    """Middleware для отладки с выводом stack trace в ответах"""
    
    def __init__(self, app, debug: bool = False):
        self.app = app
        self.debug = debug
    
    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        
        request = Request(scope, receive)
        
        try:
            # Пытаемся выполнить запрос
            await self.app(scope, receive, send)
            
        except HTTPException as exc:
            logger.warning(
                "HTTP exception",
                path=request.url.path,
                method=request.method,
                status_code=exc.status_code,
                detail=exc.detail,
            )
            # Перехватываем HTTPException
            if self.debug:
                response = self._create_http_exception_response(exc, request)
            else:
                response = JSONResponse(
                    status_code=exc.status_code,
                    content={"detail": exc.detail}
                )
            await response(scope, receive, send)
            
        except RequestValidationError as exc:
            # FastAPI-обработчик уже зарегистрирован (validation_exception_handler).
            # Сюда попадаем, только если обработчик не сработал — логируем и пробрасываем.
            logger.warning(
                "Validation error leaked to middleware",
                path=request.url.path,
                method=request.method,
                errors=exc.errors(),
            )
            raise exc
            
        except Exception as exc:
            logger.exception(
                "Unhandled exception",
                path=request.url.path,
                method=request.method,
                exc_type=type(exc).__name__,
                exc_message=str(exc),
            )
            # Перехватываем все остальные исключения
            if self.debug:
                response = self._create_debug_response(exc, request)
            else:
                response = JSONResponse(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    content={"detail": "Internal server error"}
                )
            await response(scope, receive, send)
    
    def _create_http_exception_response(
        self, exc: HTTPException, request: Request
    ) -> JSONResponse:
        traceback_str = traceback.format_exc()
        content = {
            "detail": exc.detail,
            "type": type(exc).__name__,
            "status_code": exc.status_code,
            "path": request.url.path,
            "method": request.method,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "debug": True,
        }
        if traceback_str and "NoneType: None" not in traceback_str:
            content["traceback"] = traceback_str.split("\n")
        return JSONResponse(status_code=exc.status_code, content=content)
    
    def _create_debug_response(self, exc: Exception, request: Request) -> JSONResponse:
        traceback_str = traceback.format_exc()
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "detail": str(exc),
                "type": type(exc).__name__,
                "traceback": traceback_str.split("\n"),
                "path": request.url.path,
                "method": request.method,
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "debug": True,
            },
        )