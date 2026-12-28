import traceback
from typing import Optional
from uuid import UUID
from fastapi import APIRouter, Depends, Query, HTTPException, Response, status
from pydantic import BaseModel, Field

from src.shared.helpers import decode_plus
from src.domain.entities import Quote, QuoteId
from src.application.use_cases.quotes import (
    GetQuoteUseCase,
    GetRandomQuoteUseCase,
    SearchQuotesUseCase,
    CreateQuoteUseCase,
    RateQuoteUseCase,
    DeleteQuoteUseCase
)
from src.infrastructure.unit_of_work import SqlAlchemyUnitOfWork
from src.presentation.api.dependencies import get_uow
from src.presentation.api.schemas import ErrorResponse, ValidationErrorResponse

router = APIRouter(prefix="/quotes", tags=["quotes"])


# Pydantic схемы
class QuoteResponse(BaseModel):
    id: UUID
    text: str
    author: Optional[str] = None
    category: Optional[str] = None
    era: Optional[str] = None
    source: Optional[str] = None
    language: str
    rating: int
    created_at: str
    
    class Config:
        from_attributes = True
    
    @classmethod
    def from_domain(cls, quote: Quote) -> "QuoteResponse":
        return cls(
            id=quote.id.value,
            text=str(quote.text),
            author=quote.author.name if quote.author else None,
            category=quote.category.name if quote.category else None,
            era=quote.era.name if quote.era else None,
            source=quote.source,
            language=str(quote.language),
            rating=quote.rating.value,
            created_at=quote.created_at.isoformat()
        )


class CreateQuoteRequest(BaseModel):
    text: str = Field(..., min_length=10, max_length=2000)
    author: Optional[str] = Field(None, max_length=200)
    category: Optional[str] = Field(None, max_length=100)
    era: Optional[str] = Field(None, max_length=100)
    source: Optional[str] = Field(None, max_length=500)
    language: str = Field("ru", pattern="^[a-z]{2}$")


class QuoteListResponse(BaseModel):
    items: list[QuoteResponse]
    total: int
    page: int
    total_pages: int
    page_size: int

@router.get("/random", response_model=list[QuoteResponse], responses={
    422: {"model": ValidationErrorResponse, "description": "Validation error (request or domain)"},
})
async def get_random_quote(
    category: Optional[str] = Query(None),
    era: Optional[str] = Query(None),
    min_rating: int = Query(0, ge=0),
    limit: int = Query(1, ge=1, le=10),
    uow: SqlAlchemyUnitOfWork = Depends(get_uow)
):
    """Получить случайную цитату"""
    category = decode_plus(category)
    era = decode_plus(era)

    use_case = GetRandomQuoteUseCase(uow)
    quotes = await use_case.execute(category, era, min_rating, limit)

    return [QuoteResponse.from_domain(q) for q in quotes]

@router.get("/{quote_id}", response_model=QuoteResponse, responses={
    404: {"model": ErrorResponse, "description": "Quote not found"},
    422: {"model": ValidationErrorResponse, "description": "Validation error (request or domain)"},
})
async def get_quote(
    quote_id: UUID,
    uow: SqlAlchemyUnitOfWork = Depends(get_uow)
):
    """Получить цитату по ID"""
    use_case = GetQuoteUseCase(uow)
    quote = await use_case.execute(QuoteId(quote_id))
    return QuoteResponse.from_domain(quote)

@router.get("/", response_model=QuoteListResponse, responses={
    422: {"model": ValidationErrorResponse, "description": "Validation error (request or domain)"},
})
async def search_quotes(
    query: Optional[str] = Query(None),
    author: Optional[str] = Query(None),
    category: Optional[str] = Query(None),
    era: Optional[str] = Query(None),
    language: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    sort_by: str = Query("rating", pattern="^(rating|created_at)$"),
    sort_desc: bool = Query(True),
    uow: SqlAlchemyUnitOfWork = Depends(get_uow)
):
    """Поиск цитат с фильтрацией и пагинацией"""
    query = decode_plus(query)
    author = decode_plus(author)
    category = decode_plus(category)
    era = decode_plus(era)

    use_case = SearchQuotesUseCase(uow)
    quotes, total, total_pages = await use_case.execute(
        query=query,
        author=author,
        category=category,
        era=era,
        language=language,
        page=page,
        page_size=page_size,
        sort_by=sort_by,
        sort_desc=sort_desc
    )
    
    return QuoteListResponse(
        items=[QuoteResponse.from_domain(q) for q in quotes],
        total=total,
        page=page,
        total_pages=total_pages,
        page_size=page_size
    )


@router.post("/", response_model=QuoteResponse, status_code=status.HTTP_201_CREATED, responses={
    409: {"model": ErrorResponse, "description": "Quote with this text and author already exists"},
    422: {"model": ValidationErrorResponse, "description": "Validation error (request or domain)"},
})
async def create_quote(
    request: CreateQuoteRequest,
    uow: SqlAlchemyUnitOfWork = Depends(get_uow)
):
    """Создать новую цитату"""
    use_case = CreateQuoteUseCase(uow)
    quote = await use_case.execute(
        text=request.text,
        author_name=request.author,
        category_name=request.category,
        era_name=request.era,
        source=request.source,
        language=request.language
    )
    return QuoteResponse.from_domain(quote)

@router.post("/{quote_id}/rate", response_model=QuoteResponse, responses={
    404: {"model": ErrorResponse, "description": "Quote not found"},
    422: {"model": ValidationErrorResponse, "description": "Validation error (request or domain)"},
})
async def rate_quote(
    quote_id: UUID,
    increment: int = Query(1, ge=-10, le=10),
    uow: SqlAlchemyUnitOfWork = Depends(get_uow)
):
    """Оценить цитату"""
    use_case = RateQuoteUseCase(uow)
    quote = await use_case.execute(QuoteId(quote_id), increment)
    return QuoteResponse.from_domain(quote)

@router.delete("/{quote_id}", status_code=status.HTTP_204_NO_CONTENT, responses={
    404: {"model": ErrorResponse, "description": "Quote not found"},
    422: {"model": ValidationErrorResponse, "description": "Validation error (request or domain)"},
})
async def delete_quote(
    quote_id: UUID,
    uow: SqlAlchemyUnitOfWork = Depends(get_uow)
):
    """Удалить цитату по ID"""
    use_case = DeleteQuoteUseCase(uow)
    try:
        deleted = await use_case.execute(QuoteId(quote_id))
        if not deleted:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Quote {quote_id} not found"
            )
        # Возвращаем 204 No Content при успешном удалении
        return Response(status_code=status.HTTP_204_NO_CONTENT)
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "error": f"Failed to delete quote: {str(e)}",
                "traceback": traceback.format_exc().splitlines(),
            }
        )