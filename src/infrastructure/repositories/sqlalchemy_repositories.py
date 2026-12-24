from datetime import datetime, timezone
from typing import Optional, List, Tuple
from uuid import UUID

from sqlalchemy import or_, select, func, and_, desc, asc
from sqlalchemy.orm import joinedload, selectinload

from src.domain.exceptions import AuthorNotFoundException
from src.domain.entities import (
    Quote, Author, Category, Era, QuoteId
)
from src.domain.value_objects import QuoteText, Language, Rating
from src.domain.repositories import CategoryRepository, EraRepository, QuoteRepository, AuthorRepository
from src.infrastructure.database.models import (
    QuoteModel, AuthorModel, CategoryModel, EraModel
)


class SqlAlchemyQuoteRepository(QuoteRepository):
    def __init__(self, session):
        self.session = session

    def _to_domain(self, model: QuoteModel) -> Quote:
        """Преобразование модели SQLAlchemy в доменную сущность"""
        author = None
        category = None
        era = None

        if model.author:
            author = Author(
                id=model.author.id,
                name=model.author.name,
                birth_year=model.author.birth_year,
                death_year=model.author.death_year,
                bio=model.author.bio,
                created_at=model.author.created_at
            )
        if model.category:
            category = Category(
                name=model.category.name,
                id=model.category.id,
                description=model.category.description
            )
        if model.era:
            era = Era(
                name=model.era.name,
                id=model.era.id,
                start_year=model.era.start_year,
                end_year=model.era.end_year
            )
        
        return Quote(
            id=QuoteId(model.id),
            text=QuoteText(model.text),
            author=author,
            category=category,
            era=era,
            source=model.source,
            language=Language(model.language),
            rating=Rating(model.rating),
            created_at=model.created_at,
            updated_at=model.updated_at
        )

    def _to_model(self, quote: Quote) -> QuoteModel:
        """Преобразование доменной сущности в модель SQLAlchemy"""
        return QuoteModel(
            id=quote.id.value,
            text=str(quote.text),
            author_id=quote.author.id if quote.author else None,
            category_id=quote.category.id if quote.category else None,
            era_id=quote.era.id if quote.era else None,
            source=quote.source,
            language=str(quote.language),
            rating=quote.rating.value,
            created_at=quote.created_at,
            updated_at=quote.updated_at
        )

    async def get_by_id(self, quote_id: QuoteId) -> Optional[Quote]:
        stmt = (
            select(QuoteModel)
            .options(
                joinedload(QuoteModel.author),
                joinedload(QuoteModel.category),
                joinedload(QuoteModel.era),
            )
            .where(QuoteModel.id == quote_id.value)
        )
        result = await self.session.execute(stmt)
        model = result.scalar_one_or_none()
        
        return self._to_domain(model) if model else None

    async def get_random(
        self,
        category: Optional[str] = None,
        era: Optional[str] = None,
        min_rating: int = 0,
        limit: int = 1
    ) -> List[Quote]:
        # Строим базовый запрос
        stmt = (
            select(QuoteModel)
            .options(
                selectinload(QuoteModel.author),
                selectinload(QuoteModel.category),
                selectinload(QuoteModel.era)
            )
            .where(QuoteModel.rating >= min_rating)
            .order_by(func.random())
            .limit(limit)
        )
        
        # Добавляем фильтры
        if category:
            stmt = stmt.join(CategoryModel).where(CategoryModel.name == category)
        if era:
            stmt = stmt.join(EraModel).where(EraModel.name == era)
        
        result = await self.session.execute(stmt)
        models = result.scalars().all()
        
        return [self._to_domain(model) for model in models]

    async def search(
        self,
        query: Optional[str] = None,
        author: Optional[str] = None,
        category: Optional[str] = None,
        era: Optional[str] = None,
        language: Optional[Language] = None,
        limit: int = 50,
        offset: int = 0,
        sort_by: str = "rating",
        sort_desc: bool = True
    ) -> Tuple[List[Quote], int]:
        """Поиск цитат с фильтрацией"""
        # Начинаем с базового запроса
        stmt = (
            select(QuoteModel)
            .options(
                joinedload(QuoteModel.author),
                joinedload(QuoteModel.category),
                joinedload(QuoteModel.era)
            )
            .limit(limit)
            .offset(offset)
        )
        
        # Создаем запрос для подсчета общего количества
        count_stmt = select(func.count(QuoteModel.id))
        
        # Применяем фильтры
        conditions = []
        
        if query or author:
            stmt = stmt.join(AuthorModel, isouter=author is None)
            count_stmt = count_stmt.join(AuthorModel, isouter=author is None)

        if query:
            conditions.append(or_(
                QuoteModel.text.ilike(f"%{query}%"),
                AuthorModel.name.ilike(f"%{query}%"),
            ))
        if author:
            conditions.append(AuthorModel.name.ilike(f"%{author}%"))
        
        if category:
            stmt = stmt.join(CategoryModel, isouter=True)
            count_stmt = count_stmt.join(CategoryModel, isouter=True)
            conditions.append(CategoryModel.name == category)
        
        if era:
            stmt = stmt.join(EraModel, isouter=True)
            count_stmt = count_stmt.join(EraModel, isouter=True)
            conditions.append(EraModel.name == era)
        
        if language:
            conditions.append(QuoteModel.language == str(language))
        
        # Применяем все условия
        if conditions:
            stmt = stmt.where(and_(*conditions))
            count_stmt = count_stmt.where(and_(*conditions))
        
        # Сортировка
        order_column = getattr(QuoteModel, sort_by, QuoteModel.rating)
        stmt = stmt.order_by(
            desc(order_column) if sort_desc else asc(order_column)
        )
        
        # Выполняем запросы
        total_result = await self.session.execute(count_stmt)
        total = total_result.scalar_one()
        
        result = await self.session.execute(stmt)
        models = result.unique().scalars().all()
        
        return [self._to_domain(model) for model in models], total

    async def save(self, quote: Quote) -> None:
        model = self._to_model(quote)
        self.session.add(model)

    async def save_many(self, quotes: List[Quote]) -> int:
        if not quotes:
            return 0

        models = [self._to_model(q) for q in quotes]

        # Один батч-запрос вместо N запросов
        author_ids = {m.author_id for m in models if m.author_id is not None}
        if author_ids:
            stmt = select(AuthorModel.id).where(AuthorModel.id.in_(author_ids))
            result = await self.session.execute(stmt)
            existing_ids = {row[0] for row in result.all()}
            missing = author_ids - existing_ids
            if missing:
                raise AuthorNotFoundException(
                    "Authors not found: " + ", ".join(str(i) for i in missing)
                )

        self.session.add_all(models)
        return len(models)

    async def set_rating(self, quote_id: QuoteId, rating: int) -> None:
        stmt = (
            select(QuoteModel)
            .where(QuoteModel.id == quote_id.value)
        )
        result = await self.session.execute(stmt)
        model = result.scalar_one_or_none()
        
        if model:
            model.rating = max(0, rating)
            model.updated_at = datetime.now(timezone.utc)

    async def delete(self, quote_id: QuoteId) -> bool:
        stmt = (
            select(QuoteModel)
            .where(QuoteModel.id == quote_id.value)
        )
        result = await self.session.execute(stmt)
        model = result.scalar_one_or_none()
        
        if model:
            await self.session.delete(model)
            return True
        return False

    async def exists(self, text: str, author_name: Optional[str] = None) -> bool:
        stmt = select(func.count(QuoteModel.id)).where(QuoteModel.text == text)
        
        if author_name:
            stmt = (
                stmt
                .join(AuthorModel)
                .where(AuthorModel.name.ilike(author_name))
            )
        else:
            stmt = stmt.where(QuoteModel.author_id.is_(None))
        
        result = await self.session.execute(stmt)
        count = result.scalar_one()
        
        return count > 0

    async def get_daily_quote(self) -> Optional[Quote]:
        """Получение цитаты дня (основано на дате)"""
        day_of_year = datetime.now().timetuple().tm_yday
        
        stmt = (
            select(QuoteModel)
            .options(
                joinedload(QuoteModel.author),
                joinedload(QuoteModel.category),
                joinedload(QuoteModel.era),
            )
            .order_by(QuoteModel.id)  # Для детерминированности
            .offset(day_of_year % 1000)  # Простая логика на основе дня года
            .limit(1)
        )
        
        result = await self.session.execute(stmt)
        model = result.scalar_one_or_none()
        
        return self._to_domain(model) if model else None


class SqlAlchemyAuthorRepository(AuthorRepository):
    def __init__(self, session):
        self.session = session

    async def get_by_id(self, author_id: UUID) -> Optional[Author]:
        stmt = select(AuthorModel).where(AuthorModel.id == author_id)
        result = await self.session.execute(stmt)
        model = result.scalar_one_or_none()
        
        if model:
            return Author(
                id=model.id,
                name=model.name,
                birth_year=model.birth_year,
                death_year=model.death_year,
                bio=model.bio,
                created_at=model.created_at
            )
        return None

    async def find_by_name(self, name: str) -> Optional[Author]:
        stmt = select(AuthorModel).where(AuthorModel.name.ilike(name))
        result = await self.session.execute(stmt)
        model = result.scalar_one_or_none()
        
        if model:
            return Author(
                id=model.id,
                name=model.name,
                birth_year=model.birth_year,
                death_year=model.death_year,
                bio=model.bio,
                created_at=model.created_at
            )
        return None

    async def save(self, author: Author) -> None:
        model = AuthorModel(
            id=author.id,
            name=author.name,
            birth_year=author.birth_year,
            death_year=author.death_year,
            bio=author.bio,
            created_at=author.created_at,
            updated_at=author.updated_at if hasattr(author, 'updated_at') else author.created_at
        )
        self.session.add(model)

    async def ensure_exists(self, author: Author) -> Author:
        """Гарантирует, что автор существует в БД, возвращает его (существующего или нового)"""
        existing = await self.find_by_name(author.name)
        if existing:
            return existing
        
        # Сохраняем нового автора
        await self.save(author)
        # Флашим, чтобы получить ID
        await self.session.flush()
        return author


class SqlAlchemyCategoryRepository(CategoryRepository):
    def __init__(self, session):
        self.session = session

    async def get_by_id(self, category_id: UUID) -> Optional[Category]:
        stmt = select(CategoryModel).where(CategoryModel.id == category_id)
        result = await self.session.execute(stmt)
        model = result.scalar_one_or_none()

        if model:
            return Category(
                id=model.id,
                name=model.name,
                description=model.description
            )
        return None

    async def find_by_name(self, name: str) -> Optional[Category]:
        stmt = select(CategoryModel).where(CategoryModel.name.ilike(name))
        result = await self.session.execute(stmt)
        model = result.scalar_one_or_none()

        if model:
            return Category(
                id=model.id,
                name=model.name,
                description=model.description
            )
        return None

    async def save(self, category: Category) -> None:
        model = CategoryModel(
            id=category.id,
            name=category.name,
            description=category.description
        )
        self.session.add(model)

    async def ensure_exists(self, category: Category) -> Category:
        """Гарантирует, что категория существует в БД, возвращает её."""
        existing = await self.find_by_name(category.name)
        if existing:
            return existing

        await self.save(category)
        await self.session.flush()
        return category


class SqlAlchemyEraRepository(EraRepository):
    def __init__(self, session):
        self.session = session

    async def get_by_id(self, era_id: UUID) -> Optional[Era]:
        stmt = select(EraModel).where(EraModel.id == era_id)
        result = await self.session.execute(stmt)
        model = result.scalar_one_or_none()

        if model:
            return Era(
                id=model.id,
                name=model.name,
                start_year=model.start_year,
                end_year=model.end_year
            )
        return None

    async def find_by_name(self, name: str) -> Optional[Era]:
        stmt = select(EraModel).where(EraModel.name.ilike(name))
        result = await self.session.execute(stmt)
        model = result.scalar_one_or_none()

        if model:
            return Era(
                id=model.id,
                name=model.name,
                start_year=model.start_year,
                end_year=model.end_year
            )
        return None

    async def save(self, era: Era) -> None:
        model = EraModel(
            id=era.id,
            name=era.name,
            start_year=era.start_year,
            end_year=era.end_year
        )
        self.session.add(model)

    async def ensure_exists(self, era: Era) -> Era:
        """Гарантирует, что эпоха существует в БД, возвращает её."""
        existing = await self.find_by_name(era.name)
        if existing:
            return existing

        await self.save(era)
        await self.session.flush()
        return era