# Quote API

HTTP API для хранения, поиска и оценки цитат. На старте приложение поднимает таблицы в PostgreSQL и периодически подтягивает цитаты из внешних источников (по умолчанию Forismatic).

Интерактивная документация: [http://localhost:8000/api/docs](http://localhost:8000/api/docs) (доступна при `DEBUG=true`).

## Что нужно

- Python 3.11+
- PostgreSQL 15+

## Запуск

### 1. База данных

Поднимите PostgreSQL. Самый простой вариант — только контейнер с БД:

```bash
docker compose up postgres
```

Пользователь, пароль и база по умолчанию: `quote_user` / `quote_pass` / `quotes`, порт `5432`.

### 2. Переменные окружения

```bash
cp .env.example .env
```

Для локального запуска оставьте `DATABASE_URL` как в примере:

```
postgresql+asyncpg://quote_user:quote_pass@localhost:5432/quotes
```

### 3. Приложение

**Windows**

```bat
setup.bat
run.bat
```

**Любая ОС**

```bash
python -m venv venv
# Windows: venv\Scripts\activate
# Linux/macOS: source venv/bin/activate
pip install -r requirements.txt
uvicorn src.main:app --host 0.0.0.0 --port 8000 --reload
```

API будет на [http://localhost:8000](http://localhost:8000).

Таблицы создаются при старте. Опционально можно засеять авторов, категории и эпохи:

```bash
python scripts/init_db.py
```

### Docker (API + PostgreSQL)

В `docker-compose.yaml` указан путь `docker/Dockerfile` и команда `alembic upgrade head`. В репозитории Dockerfile лежит в корне, миграций Alembic нет — таблицы создаёт само приложение. Пока compose не поправлен, API удобнее запускать локально, а Postgres — через `docker compose up postgres`.

Собрать образ вручную:

```bash
docker build -t quote-api .
docker run --rm -p 8000:8000 --env-file .env quote-api
```

`DATABASE_URL` в этом случае должен указывать на хост, доступный из контейнера (не `localhost`).

## Эндпоинты

Префикс API: `/api/v1`.

### Служебные

| Метод | Путь | Описание |
| --- | --- | --- |
| `GET` | `/health` | Жив ли процесс |
| `GET` | `/api/v1/admin/health` | Health с меткой времени |
| `POST` | `/api/v1/admin/update-quotes` | Сразу подтянуть цитаты из внешних источников |

```bash
curl http://localhost:8000/health
curl -X POST http://localhost:8000/api/v1/admin/update-quotes
```

### Цитаты

| Метод | Путь | Описание |
| --- | --- | --- |
| `GET` | `/api/v1/quotes/random` | Случайные цитаты |
| `GET` | `/api/v1/quotes/` | Поиск с фильтрами и пагинацией |
| `GET` | `/api/v1/quotes/{id}` | Одна цитата |
| `POST` | `/api/v1/quotes/` | Создать |
| `POST` | `/api/v1/quotes/{id}/rate` | Изменить рейтинг |
| `DELETE` | `/api/v1/quotes/{id}` | Удалить (`204`) |

**Случайные цитаты** — query-параметры: `category`, `era`, `min_rating` (по умолчанию `0`), `limit` (1–10, по умолчанию `1`).

```bash
curl "http://localhost:8000/api/v1/quotes/random?limit=3&min_rating=0"
```

**Поиск** — `query`, `author`, `category`, `era`, `language`, `page` (с 1), `page_size` (1–100, по умолчанию 20), `sort_by` (`rating` или `created_at`), `sort_desc` (по умолчанию `true`).

```bash
curl "http://localhost:8000/api/v1/quotes/?author=Толстой&page=1&page_size=20"
```

Ответ списка:

```json
{
  "items": [],
  "total": 0,
  "page": 1,
  "total_pages": 0
}
```

**Создать** — `text` обязателен (10–2000 символов). Остальное необязательно: `author`, `category`, `era`, `source`, `language` (два латинских символа, по умолчанию `ru`).

```bash
curl -X POST http://localhost:8000/api/v1/quotes/ \
  -H "Content-Type: application/json" \
  -d "{\"text\": \"Знание — сила, но и сомнение тоже.\", \"author\": \"Фрэнсис Бэкон\", \"language\": \"ru\"}"
```

**Оценить** — `increment` от −10 до 10, по умолчанию `1`.

```bash
curl -X POST "http://localhost:8000/api/v1/quotes/<uuid>/rate?increment=1"
```

Цитата в ответе:

```json
{
  "id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
  "text": "...",
  "author": "Фрэнсис Бэкон",
  "source": null,
  "language": "ru",
  "rating": 1,
  "created_at": "2026-11-19T17:00:00"
}
```

## Настройки

Основные переменные из `.env.example`:

| Переменная | Зачем |
| --- | --- |
| `DATABASE_URL` | PostgreSQL (драйвер `asyncpg`) |
| `DEBUG` | Swagger/ReDoc и подробные ошибки |
| `UPDATE_INTERVAL` | Как часто майнер ходит за внешними цитатами (секунды) |
| `UPDATE_FORISMATIC` / `UPDATE_WIKIQUOTE` | Какие источники включены (`True`/`False`) |
| `TESTING` | `true` отключает фоновый майнер |
| `BACKEND_CORS_ORIGINS` | Разрешённые origin через запятую |

Фоновый майнер стартует вместе с API, если `TESTING` не включён.
