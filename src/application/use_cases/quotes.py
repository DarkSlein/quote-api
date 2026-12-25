from typing import Optional, List, Tuple

import structlog

from src.shared.helpers import normalize_optional_str
from src.application.services.external_quote_service import ExternalQuoteService
from src.domain.entities import Category, Era, Quote, Author, QuoteId
from src.domain.repositories import UnitOfWork
from src.domain.value_objects import QuoteText, Language, UpdateResult, QuoteSource
from src.domain.exceptions import (
    QuoteNotFoundException,
    QuoteAlreadyExistsException
)


logger = structlog.get_logger()

class GetQuoteUseCase:
    def __init__(self, uow: UnitOfWork):
        self.uow = uow

    async def execute(self, quote_id: QuoteId) -> Quote:
        async with self.uow:
            quote = await self.uow.quotes.get_by_id(quote_id)
            if not quote:
                raise QuoteNotFoundException(f"Quote {quote_id} not found")
            return quote


class GetRandomQuoteUseCase:
    def __init__(self, uow: UnitOfWork):
        self.uow = uow

    async def execute(
        self,
        category: Optional[str] = None,
        era: Optional[str] = None,
        min_rating: int = 0,
        limit: int = 1
    ) -> List[Quote]:
        async with self.uow:
            return await self.uow.quotes.get_random(category, era, min_rating, limit)


class SearchQuotesUseCase:
    def __init__(self, uow: UnitOfWork):
        self.uow = uow

    async def execute(
        self,
        query: Optional[str] = None,
        author: Optional[str] = None,
        category: Optional[str] = None,
        era: Optional[str] = None,
        language: Optional[str] = None,
        page: int = 1,
        page_size: int = 20,
        sort_by: str = "rating",
        sort_desc: bool = True
    ) -> Tuple[List[Quote], int, int]:
        async with self.uow:
            offset = (page - 1) * page_size
            lang = Language(language) if language else None
            
            quotes, total = await self.uow.quotes.search(
                query=query,
                author=author,
                category=category,
                era=era,
                language=lang,
                limit=page_size,
                offset=offset,
                sort_by=sort_by,
                sort_desc=sort_desc
            )
            
            total_pages = (total + page_size - 1) // page_size if total > 0 else 1
            return quotes, total, total_pages


class CreateQuoteUseCase:
    def __init__(self, uow: UnitOfWork):
        self.uow = uow

    async def execute(
        self,
        text: str,
        author_name: Optional[str] = None,
        category_name: Optional[str] = None,
        era_name: Optional[str] = None,
        source: Optional[str] = None,
        language: str = "ru"
    ) -> Quote:
        author_name = normalize_optional_str(author_name)
        category_name = normalize_optional_str(category_name)
        era_name = normalize_optional_str(era_name)
        source = normalize_optional_str(source)

        async with self.uow:
            # Проверяем, существует ли уже такая цитата
            exists = await self.uow.quotes.exists(text, author_name)
            if exists:
                raise QuoteAlreadyExistsException("Quote already exists")

            # Ищем или создаем автора
            author = None
            if author_name:
                author = await self.uow.authors.find_by_name(author_name)
                if not author:
                    author = Author(name=author_name)
                    await self.uow.authors.save(author)

            # Ищем или создаём категорию
            category = None
            if category_name:
                category = await self.uow.categories.find_by_name(category_name)
                if not category:
                    category = Category(name=category_name)
                    await self.uow.categories.save(category)

            # Ищем или создаём эру
            era = None
            if era_name:
                era = await self.uow.eras.find_by_name(era_name)
                if not era:
                    era = Era(name=era_name)
                    await self.uow.eras.save(era)

            # Создаем цитату
            quote = Quote(
                text=QuoteText(text),
                author=author,
                source=source,
                language=Language(language),
                category=category,
                era=era,
            )

            await self.uow.quotes.save(quote)
            await self.uow.commit()
            
            return quote


class RateQuoteUseCase:
    def __init__(self, uow: UnitOfWork):
        self.uow = uow

    async def execute(self, quote_id: QuoteId, increment: int = 1) -> Quote:
        async with self.uow:
            quote = await self.uow.quotes.get_by_id(quote_id)
            if not quote:
                raise QuoteNotFoundException(f"Quote {quote_id} not found")

            quote.rate(increment)
            await self.uow.quotes.set_rating(quote_id, quote.rating.value)
            await self.uow.commit()
            
            return quote


class UpdateQuotesFromExternalSourceUseCase:
    def __init__(self, uow: UnitOfWork, external_service: ExternalQuoteService):
        self.uow = uow
        self.external_service = external_service

    async def execute(self, source: QuoteSource) -> UpdateResult:
        added = 0
        updated = 0
        errors = 0

        async with self.uow:
            try:
                external_quotes = await self.external_service.fetch_quotes(source)
                quotes_to_save = []
                
                for external_quote in external_quotes:
                    try:
                        # Получаем текст цитаты
                        quote_text = str(external_quote.text) if hasattr(external_quote.text, '__str__') else external_quote.text
                        author_name = external_quote.author.name if external_quote.author else None
                        
                        # Проверяем, существует ли уже такая цитата
                        exists = await self.uow.quotes.exists(quote_text, author_name)
                        
                        if exists:
                            updated += 1
                            continue
                        
                        # Сохраняем автора перед добавлением цитаты
                        if external_quote.author:
                            # Ищем существующего автора
                            existing_author = await self.uow.authors.find_by_name(external_quote.author.name)
                            
                            if existing_author:
                                # Используем существующего автора
                                external_quote.author = existing_author
                            else:
                                # Сохраняем нового автора
                                await self.uow.authors.save(external_quote.author)
                                # Флашим, чтобы получить ID автора
                                await self.uow.session.flush()
                        
                        # Добавляем цитату в список для сохранения
                        quotes_to_save.append(external_quote)
                        
                    except Exception as e:
                        errors += 1
                        continue
                
                # Сохраняем цитаты ПОСЛЕ сохранения всех авторов
                if quotes_to_save:
                    saved_count = await self.uow.quotes.save_many(quotes_to_save)
                    added += saved_count
                
                await self.uow.commit()
                return UpdateResult(
                    source=source,
                    added=added,
                    updated=updated,
                    errors=errors
                )
                
            except Exception as e:
                await self.uow.rollback()
                raise

class DeleteQuoteUseCase:
    def __init__(self, uow: UnitOfWork):
        self.uow = uow

    async def execute(self, quote_id: QuoteId) -> bool:
        """Удаляет цитату по ID. Возвращает True если удалено, False если не найдено."""
        async with self.uow:
            # Проверяем существование цитаты (опционально, но рекомендуется)
            existing_quote = await self.uow.quotes.get_by_id(quote_id)
            if not existing_quote:
                raise QuoteNotFoundException(f"Quote {quote_id} not found")
            
            # Удаляем цитату
            deleted = await self.uow.quotes.delete(quote_id)
            if deleted:
                await self.uow.commit()
            return deleted