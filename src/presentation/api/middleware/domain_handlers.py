from fastapi import Request, status
from fastapi.responses import JSONResponse

from src.domain.exceptions import QuoteAlreadyExistsException, QuoteNotFoundException

async def quote_already_exists_handler(
    request: Request, 
    exc: QuoteAlreadyExistsException
) -> JSONResponse:
    return JSONResponse(
        status_code=status.HTTP_409_CONFLICT,
        content={"detail": str(exc)},
    )

async def quote_not_found_handler(
    request: Request,
    exc: QuoteNotFoundException
) -> JSONResponse:
    return JSONResponse(
        status_code=status.HTTP_404_NOT_FOUND,
        content={"detail": str(exc)},
    )