from typing import Any, Optional

from src.domain.repositories import (
    CategoryRepository, 
    EraRepository, 
    UnitOfWork, 
    QuoteRepository, 
    AuthorRepository
)
from src.infrastructure.repositories.sqlalchemy_repositories import (
    SqlAlchemyCategoryRepository,
    SqlAlchemyEraRepository,
    SqlAlchemyQuoteRepository,
    SqlAlchemyAuthorRepository
)
from src.infrastructure.database.session import database


class SqlAlchemyUnitOfWork(UnitOfWork):
    def __init__(self):
        self.session = None
        self._quotes: Optional[QuoteRepository] = None
        self._authors: Optional[AuthorRepository] = None
        self._categories: Optional[CategoryRepository] = None
        self._eras: Optional[EraRepository] = None

    async def __aenter__(self):
        self.session = database.session_factory()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if exc_type is not None:
            await self.rollback()
        if self.session:
            await self.session.close()

    @property
    def quotes(self) -> QuoteRepository:
        if self._quotes is None:
            self._quotes = SqlAlchemyQuoteRepository(self.session)
        return self._quotes

    @property
    def authors(self) -> AuthorRepository:
        if self._authors is None:
            self._authors = SqlAlchemyAuthorRepository(self.session)
        return self._authors

    @property
    def categories(self) -> CategoryRepository:
        if self._categories is None:
            self._categories = SqlAlchemyCategoryRepository(self.session)
        return self._categories

    @property
    def eras(self) -> EraRepository:
        if self._eras is None:
            self._eras = SqlAlchemyEraRepository(self.session)
        return self._eras

    async def commit(self):
        await self.session.commit()

    async def rollback(self):
        await self.session.rollback()

    async def flush(self):
        await self.session.flush()